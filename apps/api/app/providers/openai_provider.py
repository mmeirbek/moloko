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
    ModelInfo,
    ProviderError,
    ToolCall,
    Usage,
    error_kind_for_status,
    parse_arguments,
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
    for m in req.messages:
        if m.role == "tool":
            out.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": m.content})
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
            out.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": m.content},
                        *(
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{img.media_type};base64,{img.data_b64}"
                                },
                            }
                            for img in m.images
                        ),
                    ],
                }
            )
        else:
            out.append({"role": m.role, "content": m.content})
    return out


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


def _kwargs(req: ChatRequest) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"model": req.model, "messages": _messages(req)}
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


class ToolCallParts:
    """Tool calls assembled from stream fragments. OpenAI sends the ``index`` on every
    fragment, the ``id`` and name on the first and the arguments in pieces. Compatible
    platforms differ: some send each call whole in one chunk, some omit ``index``, some reuse
    index 0 for every call. So: by index, unless a different id arrives for it (a new call);
    without an index by id; with neither, the fragment continues the latest call."""

    def __init__(self) -> None:
        self._calls: list[dict[str, Any]] = []
        self._by_index: dict[int, int] = {}
        self._by_id: dict[str, int] = {}
        self._emitted = 0

    def _new(self, index: int | None, call_id: str | None) -> int:
        self._calls.append({"id": call_id or "", "name": "", "args": []})
        position = len(self._calls) - 1
        if index is not None:
            self._by_index[index] = position
        if call_id:
            self._by_id[call_id] = position
        return position

    def _position(self, index: int | None, call_id: str | None) -> int:
        if call_id and call_id in self._by_id:
            return self._by_id[call_id]
        if index is not None and index in self._by_index:
            position = self._by_index[index]
            known = self._calls[position]["id"]
            if call_id and known and known != call_id:
                return self._new(index, call_id)
            if call_id and not known:
                self._calls[position]["id"] = call_id
                self._by_id[call_id] = position
            return position
        if index is None and not call_id and self._calls:
            return len(self._calls) - 1
        return self._new(index, call_id)

    def add(self, fragment: Any) -> None:
        position = self._position(getattr(fragment, "index", None), getattr(fragment, "id", None))
        call = self._calls[position]
        function = getattr(fragment, "function", None)
        if function is not None:
            if function.name and not call["name"]:
                call["name"] = function.name
            if function.arguments:
                call["args"].append(function.arguments)

    def _call(self, position: int) -> ToolCall | None:
        call = self._calls[position]
        if not call["name"]:
            return None  # nothing to run: a malformed fragment
        call_id = call["id"] or f"call_{position}"
        return ToolCall(
            id=call_id, name=call["name"], arguments=parse_arguments("".join(call["args"]))
        )

    def finish(self) -> list[ToolCall]:
        """The calls not handed out yet (at a finish reason or the end of the stream)."""
        ready = [self._call(i) for i in range(self._emitted, len(self._calls))]
        self._emitted = len(self._calls)
        return [c for c in ready if c is not None]

    def all(self) -> tuple[ToolCall, ...]:
        return tuple(c for c in (self._call(i) for i in range(len(self._calls))) if c is not None)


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
    ) -> None:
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
    ) -> str:
        try:
            kwargs: dict[str, Any] = {"model": model, "file": (filename, audio)}
            if language:
                kwargs["language"] = language
            resp = await self._client.audio.transcriptions.create(**kwargs)
            return str(getattr(resp, "text", "") or "")
        except openai.OpenAIError as exc:
            raise _map_error(exc) from exc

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
            resp = await self._client.chat.completions.create(**_kwargs(req))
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
                id=tc.id, name=tc.function.name, arguments=parse_arguments(tc.function.arguments)
            )
            for tc in (choice.message.tool_calls or [])
            if getattr(tc, "function", None) is not None
        )
        usage = Usage(
            **_usage_fields(resp.usage),
        )
        return ChatResult(
            text=choice.message.content or getattr(choice.message, "refusal", None) or "",
            tool_calls=calls,
            usage=usage,
            stop_reason=choice.finish_reason,
            model=resp.model,
        )

    async def _open_stream(self, req: ChatRequest) -> tuple[ChatRequest, Any]:
        """The stream, and the request it was opened with (without pictures for a model that
        rejected them)."""
        try:
            return req, await self._client.chat.completions.create(
                **_kwargs(req), stream=True, stream_options={"include_usage": True}
            )
        except openai.OpenAIError as exc:
            if not _rejected_pictures(req, _map_error(exc)):
                raise
        req = without_images(req)  # a text-only model: the same chat, words only
        return req, await self._client.chat.completions.create(
            **_kwargs(req), stream=True, stream_options={"include_usage": True}
        )

    async def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]:
        parts: list[str] = []
        calls = ToolCallParts()
        usage = Usage()
        finish: str | None = None
        model: str | None = None
        try:
            req, stream = await self._open_stream(req)
            async for chunk in stream:
                model = chunk.model or model
                if chunk.usage is not None:
                    usage = Usage(**_usage_fields(chunk.usage))
                for choice in chunk.choices:
                    delta = choice.delta
                    text = (delta.content or getattr(delta, "refusal", None)) if delta else None
                    if text:
                        parts.append(text)
                        yield ChatChunk(text=text)
                    for fragment in (delta.tool_calls if delta else None) or []:
                        calls.add(fragment)
                    if choice.finish_reason:
                        finish = choice.finish_reason
                        for call in calls.finish():
                            yield ChatChunk(tool_call=call)
        except openai.OpenAIError as exc:
            raise _map_error(exc) from exc
        for call in calls.finish():  # a platform that never sent a finish reason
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
