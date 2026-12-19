"""OpenAI adapter (official SDK, API-key auth only). Uses the Chat Completions API."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Any

import httpx2
import openai

from app.providers.base import (
    ChatChunk,
    ChatRequest,
    ChatResult,
    ImagePart,
    ModelInfo,
    ProviderError,
    ToolCall,
    Usage,
    error_kind_for_status,
    parse_tool_arguments,
)


def _map_error(exc: Exception) -> ProviderError:
    if isinstance(exc, openai.APITimeoutError):
        return ProviderError("timeout", str(exc), provider="openai")
    if isinstance(exc, openai.APIConnectionError):
        return ProviderError("unavailable", str(exc), provider="openai")
    if isinstance(exc, openai.APIStatusError):
        return ProviderError(error_kind_for_status(exc.status_code), str(exc), provider="openai")
    return ProviderError("unknown", repr(exc), provider="openai")


def _messages(req: ChatRequest) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if req.system:
        out.append({"role": "system", "content": req.system})
    shown: list[ImagePart] = []  # pictures from the tool results just above
    for m in req.messages:
        if m.role != "tool" and shown:
            out.append(_user(_SHOWN_BY_TOOLS, tuple(shown)))
            shown = []
        if m.role == "tool":
            # A tool message takes text only: its pictures follow all the results of the
            # turn (the results must stay together) as one user message.
            out.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": m.content})
            shown += m.images
        elif m.role == "assistant" and m.tool_calls:
            out.append(
                {
                    "role": "assistant",
                    "content": m.content or None,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                        }
                        for tc in m.tool_calls
                    ],
                }
            )
        elif m.role == "user" and m.images:
            out.append(_user(m.content, m.images))
        else:
            out.append({"role": m.role, "content": m.content})
    if shown:
        out.append(_user(_SHOWN_BY_TOOLS, tuple(shown)))
    return out


_SHOWN_BY_TOOLS = "[The pictures the tool calls above showed]"


def _user(text: str, images: tuple[ImagePart, ...]) -> dict[str, Any]:
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": text},
            *(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{img.media_type};base64,{img.data_b64}"},
                }
                for img in images
            ),
        ],
    }


def without_images(req: ChatRequest) -> ChatRequest:
    """The request for a model that takes text only (many free models, e.g. GPT-OSS on Groq,
    reject a picture with 400 «content must be a string»): pictures become a note."""
    return replace(
        req,
        messages=tuple(
            replace(
                m,
                images=(),
                content=f"{m.content}\n\n[{len(m.images)} picture(s) attached — this model "
                "cannot see pictures]",
            )
            if m.images
            else m
            for m in req.messages
        ),
    )


def _rejected_pictures(req: ChatRequest, error: ProviderError) -> bool:
    return error.kind == "bad_request" and any(m.images for m in req.messages)


def _kwargs(req: ChatRequest, thinking: bool) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"model": req.model, "messages": _messages(req)}
    if not thinking:
        kwargs["reasoning_effort"] = "none"
    if req.max_tokens is not None:
        kwargs["max_completion_tokens"] = req.max_tokens
    if req.temperature is not None:
        kwargs["temperature"] = req.temperature
    if req.tools:
        kwargs["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.input_schema,
                },
            }
            for t in req.tools
        ]
    return kwargs


class _StreamedCalls:
    """Tool calls assembled from ``delta.tool_calls`` fragments. OpenAI sends the id and name in
    the first fragment of each ``index`` and appends arguments after it; some compatible
    platforms send a whole call in one fragment, omit ``index`` (then the id is the key, else
    the position in the chunk) or reuse one ``index`` for calls with different ids."""

    def __init__(self) -> None:
        self._calls: list[dict[str, Any]] = []
        self._slots: dict[tuple[str, Any], int] = {}
        self._emitted = 0

    def add(self, position: int, fragment: Any) -> None:
        index = getattr(fragment, "index", None)
        call_id = getattr(fragment, "id", None) or None
        if index is not None:
            slot: tuple[str, Any] = ("index", index)
        elif call_id:
            slot = ("id", call_id)
        else:
            slot = ("position", position)
        n = self._slots.get(slot)
        if n is None or (call_id and self._calls[n]["id"] not in (None, call_id)):
            n = len(self._calls)
            self._slots[slot] = n
            self._calls.append({"id": call_id, "name": "", "arguments": []})
        call = self._calls[n]
        call["id"] = call["id"] or call_id
        function = getattr(fragment, "function", None)
        if function is not None:
            call["name"] = call["name"] or getattr(function, "name", None) or ""
            if arguments := getattr(function, "arguments", None):
                call["arguments"].append(arguments)

    def all(self) -> tuple[ToolCall, ...]:
        return tuple(
            ToolCall(
                id=call["id"] or f"call_{n}",
                name=call["name"],
                arguments=parse_tool_arguments("".join(call["arguments"])),
            )
            for n, call in enumerate(self._calls)
            if call["name"]
        )

    def take_new(self) -> tuple[ToolCall, ...]:
        """The finished calls not yet yielded (called when the answer ends)."""
        calls = self.all()
        new, self._emitted = calls[self._emitted :], len(calls)
        return new


# Always passed explicitly: when base_url is None the SDK falls back to the OPENAI_BASE_URL
# environment variable, which must never be able to redirect our API key elsewhere.
OFFICIAL_BASE_URL = "https://api.openai.com/v1"


def _usage_fields(u: Any) -> dict[str, int | None]:
    """OpenAI counts cached prompt tokens inside ``prompt_tokens``; split them out so they are
    priced as cache reads (like Anthropic's)."""
    if u is None:
        return {"input_tokens": None, "output_tokens": None}
    details = getattr(u, "prompt_tokens_details", None)
    cached = int(getattr(details, "cached_tokens", 0) or 0) if details is not None else 0
    prompt = int(u.prompt_tokens or 0)
    return {
        "input_tokens": max(prompt - cached, 0),
        "output_tokens": u.completion_tokens,
        "cache_read_tokens": cached or None,
    }


class OpenAIProvider:
    name = "openai"

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str | None = None,
        timeout: float = 120.0,
        http_client: httpx2.AsyncClient | None = None,
        thinking: bool = True,
    ) -> None:
        self._thinking = thinking
        # Retries are handled by the gateway, so the SDK must not retry on its own.
        self._client = openai.AsyncOpenAI(
            api_key=api_key,
            base_url=base_url or OFFICIAL_BASE_URL,
            timeout=timeout,
            max_retries=0,
            http_client=http_client,
        )

    async def aclose(self) -> None:
        await self._client.close()

    async def list_models(self) -> list[ModelInfo]:
        try:
            page = await self._client.models.list()
            models = [ModelInfo(id=m.id) async for m in page]
            return sorted(models, key=lambda m: m.id)
        except openai.OpenAIError as exc:
            raise _map_error(exc) from exc

    # --- voice and search (owner's OpenAI key; models come from settings) -----------------

    async def transcribe(
        self, audio: bytes, filename: str, model: str, language: str | None = None
    ) -> tuple[str, Usage | None]:
        """The text, and the tokens billed (None for a model billed by the minute)."""
        try:
            kwargs: dict[str, Any] = {"model": model, "file": (filename, audio)}
            if language:
                kwargs["language"] = language
            resp = await self._client.audio.transcriptions.create(**kwargs)
        except openai.OpenAIError as exc:
            raise _map_error(exc) from exc
        billed: Any = getattr(resp, "usage", None)
        used = (
            Usage(input_tokens=billed.input_tokens, output_tokens=billed.output_tokens)
            if getattr(billed, "type", None) == "tokens"
            else None
        )
        return str(getattr(resp, "text", "") or ""), used

    async def speak(
        self, text: str, model: str, voice: str, instructions: str | None = None
    ) -> bytes:
        """Text to speech (Sprint 15): MP3 bytes."""
        try:
            kwargs: dict[str, Any] = {
                "model": model,
                "voice": voice,
                "input": text,
                "response_format": "mp3",
            }
            if instructions:
                kwargs["instructions"] = instructions
            resp = await self._client.audio.speech.create(**kwargs)
            return bytes(resp.content)
        except openai.OpenAIError as exc:
            raise _map_error(exc) from exc

    async def embed(
        self, texts: list[str], model: str, dimensions: int | None = None
    ) -> tuple[list[list[float]], int | None]:
        """Vectors for `texts` and the tokens used."""
        try:
            kwargs: dict[str, Any] = {"model": model, "input": texts}
            if dimensions:
                kwargs["dimensions"] = dimensions
            resp = await self._client.embeddings.create(**kwargs)
            vectors = [list(d.embedding) for d in sorted(resp.data, key=lambda d: d.index)]
            used = getattr(resp.usage, "total_tokens", None) if resp.usage else None
            return vectors, used
        except openai.OpenAIError as exc:
            raise _map_error(exc) from exc

    async def complete(self, req: ChatRequest) -> ChatResult:
        try:
            resp = await self._client.chat.completions.create(**_kwargs(req, self._thinking))
        except openai.OpenAIError as exc:
            error = _map_error(exc)
            if not _rejected_pictures(req, error):
                raise error from exc
            return await self.complete(without_images(req))
        if not resp.choices:
            raise ProviderError("unknown", "empty choices", provider="openai")
        choice = resp.choices[0]
        calls = tuple(
            ToolCall(
                id=tc.id,
                name=tc.function.name,
                arguments=parse_tool_arguments(tc.function.arguments),
            )
            for tc in (choice.message.tool_calls or [])
            if getattr(tc, "function", None) is not None
        )
        usage = Usage(
            **_usage_fields(resp.usage),
        )
        return ChatResult(
            text=choice.message.content or "",
            tool_calls=calls,
            usage=usage,
            stop_reason=choice.finish_reason,
            model=resp.model,
        )

    async def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]:
        parts: list[str] = []
        calls = _StreamedCalls()
        usage = Usage()
        finish: str | None = None
        model: str | None = None
        try:
            try:
                stream = await self._client.chat.completions.create(
                    **_kwargs(req, self._thinking),
                    stream=True,
                    stream_options={"include_usage": True},
                )
            except openai.OpenAIError as exc:
                if not _rejected_pictures(req, _map_error(exc)):
                    raise
                req = without_images(req)  # a text-only model: the same chat, words only
                stream = await self._client.chat.completions.create(
                    **_kwargs(req, self._thinking),
                    stream=True,
                    stream_options={"include_usage": True},
                )
            async for chunk in stream:
                model = chunk.model or model
                if chunk.usage is not None:
                    usage = Usage(**_usage_fields(chunk.usage))
                for choice in chunk.choices:
                    delta = choice.delta
                    if delta is not None and delta.content:
                        parts.append(delta.content)
                        yield ChatChunk(text=delta.content)
                    for position, fragment in enumerate(
                        (getattr(delta, "tool_calls", None) or []) if delta else []
                    ):
                        calls.add(position, fragment)
                    if choice.finish_reason:
                        finish = choice.finish_reason
                        for call in calls.take_new():
                            yield ChatChunk(tool_call=call)
        except openai.OpenAIError as exc:
            raise _map_error(exc) from exc
        for call in calls.take_new():
            yield ChatChunk(tool_call=call)
        yield ChatChunk(
            result=ChatResult(
                text="".join(parts),
                tool_calls=calls.all(),
                usage=usage,
                stop_reason=finish,
                model=model,
            )
        )
