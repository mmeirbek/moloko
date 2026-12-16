"""Anthropic adapter (official SDK, API-key auth only). Uses the Messages API."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import anthropic
import httpx2

from app.providers.base import (
    ChatChunk,
    ChatMessage,
    ChatRequest,
    ChatResult,
    ModelInfo,
    ProviderError,
    ToolCall,
    Usage,
    error_kind_for_status,
    parse_tool_arguments,
)

# The Messages API requires max_tokens; the gateway always passes one, this is a last resort.
_FALLBACK_MAX_TOKENS = 4096


def _map_error(exc: Exception) -> ProviderError:
    if isinstance(exc, anthropic.APITimeoutError):
        return ProviderError("timeout", str(exc), provider="anthropic")
    if isinstance(exc, anthropic.APIConnectionError):
        return ProviderError("unavailable", str(exc), provider="anthropic")
    if isinstance(exc, anthropic.APIStatusError):
        kind = error_kind_for_status(exc.status_code)
        if exc.status_code == 529:  # overloaded
            kind = "unavailable"
        return ProviderError(kind, str(exc), provider="anthropic")
    return ProviderError("unknown", repr(exc), provider="anthropic")


def _content(m: ChatMessage) -> list[dict[str, Any]] | str:
    if m.role == "assistant" and m.tool_calls:
        blocks: list[dict[str, Any]] = []
        if m.content:
            blocks.append({"type": "text", "text": m.content})
        blocks += [
            {"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.arguments}
            for tc in m.tool_calls
        ]
        return blocks
    if m.role == "user" and m.images:
        return [*_images(m), {"type": "text", "text": m.content}]
    return m.content


def _images(m: ChatMessage) -> list[dict[str, Any]]:
    return [
        {
            "type": "image",
            "source": {"type": "base64", "media_type": img.media_type, "data": img.data_b64},
        }
        for img in m.images
    ]


def _messages(req: ChatRequest) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in req.messages:
        if m.role == "tool":
            block = {
                "type": "tool_result",
                "tool_use_id": m.tool_call_id,
                # A picture the tool showed (a screenshot) goes inside its result.
                "content": [{"type": "text", "text": m.content}, *_images(m)]
                if m.images
                else m.content,
                "is_error": m.is_error,
            }
            # Consecutive tool results must share one user turn.
            prev = out[-1] if out else None
            if (
                prev is not None
                and prev["role"] == "user"
                and isinstance(prev["content"], list)
                and all(b.get("type") == "tool_result" for b in prev["content"])
            ):
                prev["content"].append(block)
                continue
            out.append({"role": "user", "content": [block]})
        else:
            out.append({"role": m.role, "content": _content(m)})
    return out


def _usage(u: Any) -> Usage:
    """Anthropic reports cache writes/reads apart from ``input_tokens``."""
    return Usage(
        u.input_tokens,
        u.output_tokens,
        cache_write_tokens=getattr(u, "cache_creation_input_tokens", None),
        cache_read_tokens=getattr(u, "cache_read_input_tokens", None),
    )


def _kwargs(req: ChatRequest, *, prompt_cache: bool = True) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "model": req.model,
        "messages": _messages(req),
        "max_tokens": req.max_tokens or _FALLBACK_MAX_TOKENS,
    }
    if req.system:
        kwargs["system"] = req.system
    if req.temperature is not None:
        kwargs["temperature"] = req.temperature
    if req.tools:
        kwargs["tools"] = [
            {"name": t.name, "description": t.description, "input_schema": t.input_schema}
            for t in req.tools
        ]
    if prompt_cache:
        # Automatic caching: the API caches up to the last cacheable block, so the next
        # step of an agent loop (same tools + system + earlier messages) reads that prefix
        # at the cache price instead of paying full input price again.
        kwargs["cache_control"] = {"type": "ephemeral"}
    return kwargs


# Always passed explicitly: when base_url is None the SDK falls back to ANTHROPIC_BASE_URL
# (and profile files), which must never be able to redirect our API key elsewhere.
OFFICIAL_BASE_URL = "https://api.anthropic.com"


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str | None = None,
        timeout: float = 120.0,
        http_client: httpx2.AsyncClient | None = None,
        prompt_cache: bool = True,
    ) -> None:
        self._prompt_cache = prompt_cache
        self._client = anthropic.AsyncAnthropic(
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
            models = [
                ModelInfo(id=m.id, display_name=getattr(m, "display_name", None))
                async for m in page
            ]
            return sorted(models, key=lambda m: m.id)
        except anthropic.AnthropicError as exc:
            raise _map_error(exc) from exc

    async def complete(self, req: ChatRequest) -> ChatResult:
        try:
            resp = await self._client.messages.create(
                **_kwargs(req, prompt_cache=self._prompt_cache)
            )
        except anthropic.AnthropicError as exc:
            raise _map_error(exc) from exc
        texts: list[str] = []
        calls: list[ToolCall] = []
        for block in resp.content:
            if block.type == "text":
                texts.append(block.text)
            elif block.type == "tool_use":
                args = block.input if isinstance(block.input, dict) else {"_value": block.input}
                calls.append(ToolCall(id=block.id, name=block.name, arguments=args))
        return ChatResult(
            text="".join(texts),
            tool_calls=tuple(calls),
            usage=_usage(resp.usage),
            stop_reason=resp.stop_reason,
            model=resp.model,
        )

    async def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]:
        parts: list[str] = []
        calls: list[ToolCall] = []
        # tool_use blocks being streamed, by block index: id, name, argument JSON so far
        open_calls: dict[int, tuple[str, str, list[str]]] = {}
        start_usage: Usage = Usage()
        output_tokens: int | None = None
        stop: str | None = None
        model: str | None = None
        try:
            stream = await self._client.messages.create(
                **_kwargs(req, prompt_cache=self._prompt_cache), stream=True
            )
            async for event in stream:
                if event.type == "message_start":
                    model = event.message.model
                    start_usage = _usage(event.message.usage)
                    output_tokens = start_usage.output_tokens
                elif event.type == "content_block_start":
                    block = event.content_block
                    if block.type == "tool_use":
                        open_calls[event.index] = (block.id, block.name, [])
                elif event.type == "content_block_delta":
                    if event.delta.type == "text_delta":
                        parts.append(event.delta.text)
                        yield ChatChunk(text=event.delta.text)
                    elif event.delta.type == "input_json_delta" and event.index in open_calls:
                        open_calls[event.index][2].append(event.delta.partial_json)
                elif event.type == "content_block_stop" and event.index in open_calls:
                    call_id, name, json_parts = open_calls.pop(event.index)
                    call = ToolCall(call_id, name, parse_tool_arguments("".join(json_parts)))
                    calls.append(call)
                    yield ChatChunk(tool_call=call)
                elif event.type == "message_delta":
                    stop = event.delta.stop_reason or stop
                    if event.usage is not None and event.usage.output_tokens is not None:
                        output_tokens = event.usage.output_tokens
        except anthropic.AnthropicError as exc:
            raise _map_error(exc) from exc
        yield ChatChunk(
            result=ChatResult(
                text="".join(parts),
                tool_calls=tuple(calls),
                usage=Usage(
                    start_usage.input_tokens,
                    output_tokens,
                    cache_write_tokens=start_usage.cache_write_tokens,
                    cache_read_tokens=start_usage.cache_read_tokens,
                ),
                stop_reason=stop,
                model=model,
            )
        )
