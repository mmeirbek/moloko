"""Streaming answers with tool calls: fake SDK event sequences for both adapters, the gateway's
fallback to complete(), and the mock directive."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx2
import pytest

from app.providers.anthropic_provider import AnthropicProvider
from app.providers.base import (
    ChatChunk,
    ChatMessage,
    ChatRequest,
    ChatResult,
    ModelInfo,
    ProviderError,
    ToolCall,
)
from app.providers.mock_provider import MockProvider
from app.providers.openai_provider import OpenAIProvider
from tests.test_gateway import gateway_with, target
from tests.test_provider_adapters import TOOL, mock_client, sse

REQ = ChatRequest(model="m", messages=(ChatMessage("user", "weather?"),), tools=(TOOL,))


def streaming(body: bytes) -> httpx2.AsyncClient:
    def handler(request: httpx2.Request) -> httpx2.Response:
        sent = json.loads(request.content)
        assert sent["stream"] is True and sent["tools"]
        return httpx2.Response(200, content=body, headers={"content-type": "text/event-stream"})

    return mock_client(handler)


async def collect(provider: Any, req: ChatRequest = REQ) -> list[ChatChunk]:
    try:
        return [c async for c in provider.stream(req)]
    finally:
        await provider.aclose()


def calls_of(chunks: list[ChatChunk]) -> list[ToolCall]:
    return [c.tool_call for c in chunks if c.tool_call is not None]


def check_contract(chunks: list[ChatChunk]) -> ChatResult:
    """Text deltas and tool calls, then exactly one final chunk repeating the calls."""
    assert [c.result is not None for c in chunks].count(True) == 1
    final = chunks[-1].result
    assert final is not None
    assert final.text == "".join(c.text for c in chunks)
    assert list(final.tool_calls) == calls_of(chunks)
    return final


# --- OpenAI and compatible ---------------------------------------------------------------


def oa_chunk(
    content: str | None = None,
    calls: list[dict[str, Any]] | None = None,
    finish: str | None = None,
) -> tuple[None, dict[str, Any]]:
    delta: dict[str, Any] = {}
    if content:
        delta["content"] = content
    if calls is not None:
        delta["tool_calls"] = calls
    return (
        None,
        {
            "id": "c",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "gpt-test",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
        },
    )


def fragment(
    index: int | None = None, id: str | None = None, name: str | None = None, args: str = ""
) -> dict[str, Any]:
    out: dict[str, Any] = {"function": {"arguments": args}}
    if index is not None:
        out["index"] = index
    if id is not None:
        out["id"] = id
        out["type"] = "function"
    if name is not None:
        out["function"]["name"] = name
    return out


async def openai_stream(events: list[tuple[str | None, Any]]) -> list[ChatChunk]:
    body = sse([*events, (None, "[DONE]")])
    return await collect(OpenAIProvider("sk-x", http_client=streaming(body)))


async def test_openai_streams_text_then_a_tool_call_split_across_chunks() -> None:
    chunks = await openai_stream(
        [
            oa_chunk("Let me check"),
            oa_chunk(calls=[fragment(0, "call_1", "get_weather", "")]),
            oa_chunk(calls=[fragment(0, args='{"ci')]),
            oa_chunk(calls=[fragment(0, args='ty": "Almaty"}')]),
            oa_chunk(finish="tool_calls"),
        ]
    )
    final = check_contract(chunks)
    assert [c.text for c in chunks if c.text] == ["Let me check"]
    assert calls_of(chunks) == [ToolCall("call_1", "get_weather", {"city": "Almaty"})]
    assert final.stop_reason == "tool_calls"
    # the call is yielded once it is complete, after the text
    assert chunks.index(next(c for c in chunks if c.tool_call)) > 0


async def test_openai_streams_two_tool_calls_without_text() -> None:
    chunks = await openai_stream(
        [
            oa_chunk(calls=[fragment(0, "call_a", "get_weather", '{"city": ')]),
            oa_chunk(calls=[fragment(1, "call_b", "get_weather", "")]),
            oa_chunk(calls=[fragment(0, args='"Astana"}'), fragment(1, args='{"city": "Oral"}')]),
            oa_chunk(finish="tool_calls"),
        ]
    )
    check_contract(chunks)
    assert calls_of(chunks) == [
        ToolCall("call_a", "get_weather", {"city": "Astana"}),
        ToolCall("call_b", "get_weather", {"city": "Oral"}),
    ]


@pytest.mark.parametrize(
    "fragments",
    [
        # whole calls in one chunk, no index: keyed by id
        [[fragment(None, "x1", "get_weather", '{"city": "A"}')], [fragment(None, "x2", "t2", "")]],
        # neither index nor id: keyed by position in the chunk
        [[fragment(None, None, "get_weather", '{"city": "A"}'), fragment(None, None, "t2", "")]],
        # one index reused for calls with different ids
        [[fragment(0, "x1", "get_weather", '{"city": "A"}')], [fragment(0, "x2", "t2", "{}")]],
    ],
)
async def test_openai_compatible_platform_quirks(fragments: list[list[dict[str, Any]]]) -> None:
    # finish_reason "stop" with calls and no "tool_calls": parsed at the end of the stream
    chunks = await openai_stream([*(oa_chunk(calls=f) for f in fragments), oa_chunk(finish="stop")])
    check_contract(chunks)
    calls = calls_of(chunks)
    assert [(c.name, c.arguments) for c in calls] == [
        ("get_weather", {"city": "A"}),
        ("t2", {}),
    ]
    assert len({c.id for c in calls}) == 2


async def test_openai_stream_without_finish_reason_still_yields_the_call() -> None:
    chunks = await openai_stream([oa_chunk(calls=[fragment(0, "c1", "get_weather", "not json")])])
    assert calls_of(chunks) == [ToolCall("c1", "get_weather", {"_raw": "not json"})]
    check_contract(chunks)


async def test_openai_error_mid_stream_raises_after_the_text() -> None:
    body = sse([oa_chunk("Hi"), (None, {"error": {"message": "overloaded", "type": "server"}})])
    provider = OpenAIProvider("sk-x", http_client=streaming(body))
    received: list[ChatChunk] = []
    with pytest.raises(ProviderError):
        async for chunk in provider.stream(REQ):
            received.append(chunk)
    await provider.aclose()
    assert [c.text for c in received] == ["Hi"]  # no tool call, no final chunk


# --- Anthropic ---------------------------------------------------------------------------


def an(name: str, **data: Any) -> tuple[str, dict[str, Any]]:
    return (name, {"type": name, **data})


START = an(
    "message_start",
    message={
        "id": "m",
        "type": "message",
        "role": "assistant",
        "model": "claude-test",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 9, "output_tokens": 1},
    },
)


def an_text(index: int, *texts: str) -> list[tuple[str, dict[str, Any]]]:
    return [
        an("content_block_start", index=index, content_block={"type": "text", "text": ""}),
        *(
            an("content_block_delta", index=index, delta={"type": "text_delta", "text": t})
            for t in texts
        ),
        an("content_block_stop", index=index),
    ]


def an_tool(index: int, id: str, name: str, *json_parts: str) -> list[tuple[str, dict[str, Any]]]:
    return [
        an(
            "content_block_start",
            index=index,
            content_block={"type": "tool_use", "id": id, "name": name, "input": {}},
        ),
        *(
            an(
                "content_block_delta",
                index=index,
                delta={"type": "input_json_delta", "partial_json": part},
            )
            for part in json_parts
        ),
        an("content_block_stop", index=index),
    ]


END = [
    an(
        "message_delta",
        delta={"stop_reason": "tool_use", "stop_sequence": None},
        usage={"output_tokens": 30},
    ),
    an("message_stop"),
]


async def anthropic_stream(events: list[tuple[str, Any]]) -> list[ChatChunk]:
    body = sse([START, *events, *END])
    return await collect(AnthropicProvider("sk-ant", http_client=streaming(body)))


async def test_anthropic_streams_text_then_a_tool_call_with_split_json() -> None:
    chunks = await anthropic_stream(
        [
            *an_text(0, "Сейчас ", "посмотрю"),
            *an_tool(1, "tu_1", "get_weather", '{"ci', 'ty": ', '"Almaty"}'),
        ]
    )
    final = check_contract(chunks)
    assert final.text == "Сейчас посмотрю"
    assert calls_of(chunks) == [ToolCall("tu_1", "get_weather", {"city": "Almaty"})]
    assert final.stop_reason == "tool_use"
    assert (final.usage.input_tokens, final.usage.output_tokens) == (9, 30)


async def test_anthropic_streams_two_tool_calls_and_empty_input() -> None:
    chunks = await anthropic_stream(
        [*an_tool(0, "tu_1", "get_weather", '{"city": "Oral"}'), *an_tool(1, "tu_2", "now")]
    )
    check_contract(chunks)
    assert calls_of(chunks) == [
        ToolCall("tu_1", "get_weather", {"city": "Oral"}),
        ToolCall("tu_2", "now", {}),
    ]


async def test_anthropic_error_mid_stream_raises_after_the_text() -> None:
    body = sse(
        [
            START,
            *an_text(0, "Hi")[:2],
            ("error", {"type": "error", "error": {"type": "overloaded_error", "message": "x"}}),
        ]
    )
    provider = AnthropicProvider("sk-ant", http_client=streaming(body))
    received: list[ChatChunk] = []
    with pytest.raises(ProviderError):
        async for chunk in provider.stream(REQ):
            received.append(chunk)
    await provider.aclose()
    assert [c.text for c in received] == ["Hi"]


# --- Gateway -----------------------------------------------------------------------------


class NoStreamingWithTools:
    """A compatible platform that answers 400 to a streamed request with tools."""

    name = "picky"

    def __init__(self) -> None:
        self.streams = 0
        self.completes = 0

    async def aclose(self) -> None:
        return None

    async def list_models(self) -> list[ModelInfo]:
        return []

    async def complete(self, req: ChatRequest) -> ChatResult:
        self.completes += 1
        return ChatResult(text="ok", tool_calls=(ToolCall("c1", "get_weather", {}),))

    async def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]:
        self.streams += 1
        if req.tools:
            raise ProviderError("bad_request", "stream with tools is not supported")
        yield ChatChunk(text="ok")
        yield ChatChunk(result=ChatResult(text="ok"))


async def test_gateway_falls_back_to_complete_when_streaming_with_tools_is_refused() -> None:
    provider = NoStreamingWithTools()
    gw, sleeps = gateway_with(provider, provider_max_retries=3)  # type: ignore[arg-type]
    chunks = [c async for c in gw.stream(target(), REQ)]
    check_contract(chunks)
    assert calls_of(chunks) == [ToolCall("c1", "get_weather", {})]
    assert (provider.streams, provider.completes, sleeps) == (1, 1, [])


async def test_gateway_does_not_fall_back_without_tools_or_after_a_token() -> None:
    gw, _ = gateway_with(NoStreamingWithTools())  # type: ignore[arg-type]
    plain = ChatRequest(model="m", messages=REQ.messages)
    assert [c.text async for c in gw.stream(target(), plain) if c.text] == ["ok"]

    class HalfThenBadRequest(NoStreamingWithTools):
        async def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]:
            self.streams += 1
            yield ChatChunk(text="partial")
            raise ProviderError("bad_request")

    half = HalfThenBadRequest()
    gw, _ = gateway_with(half)  # type: ignore[arg-type]
    with pytest.raises(ProviderError):
        async for _ in gw.stream(target(), REQ):
            pass
    assert (half.streams, half.completes) == (1, 0)


async def test_gateway_skips_streaming_for_a_model_marked_stream_tools_false() -> None:
    provider = NoStreamingWithTools()
    gw, _ = gateway_with(provider)  # type: ignore[arg-type]
    chunks = [c async for c in gw.stream(target(params={"stream_tools": False}), REQ)]
    assert calls_of(chunks) == [ToolCall("c1", "get_weather", {})]
    assert (provider.streams, provider.completes) == (0, 1)


# --- Mock --------------------------------------------------------------------------------


async def test_mock_tool_directive_streams_text_then_the_call_once() -> None:
    mock = MockProvider(chunk_delay=0)
    asked = ChatMessage("user", 'remember [[mock:tool:memory_add:{"text": "a {b}"}]] this')
    chunks = [c async for c in mock.stream(ChatRequest(model="mock", messages=(asked,)))]
    final = check_contract(chunks)
    assert final.text == "Echo: remember  this"
    assert calls_of(chunks) == [ToolCall("mock_tool_0", "memory_add", {"text": "a {b}"})]

    call = calls_of(chunks)[0]
    answered = (
        asked,
        ChatMessage("assistant", final.text, tool_calls=(call,)),
        ChatMessage("tool", "saved", tool_call_id=call.id),
    )
    after = await mock.complete(ChatRequest(model="mock", messages=answered))
    assert after.tool_calls == () and after.stop_reason == "end_turn"
