"""Streaming answers that call tools: the official SDKs read recorded SSE streams (HTTP mocked
at the transport), the gateway's fall-back-once rule, and the mock directive."""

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
    ToolSpec,
    Usage,
)
from app.providers.mock_provider import MockProvider
from app.providers.openai_provider import OpenAIProvider
from tests.test_gateway import gateway_with, target

TOOL = ToolSpec("get_weather", "Weather for a city", {"type": "object", "properties": {}})
REQUEST = ChatRequest(model="m", messages=(ChatMessage("user", "weather?"),), tools=(TOOL,))
SSE_HEADERS = {"content-type": "text/event-stream"}


def sse(events: list[tuple[str | None, Any]]) -> bytes:
    out = []
    for name, data in events:
        payload = data if isinstance(data, str) else json.dumps(data)
        out.append((f"event: {name}\n" if name else "") + f"data: {payload}\n\n")
    return "".join(out).encode()


def client_for(body: bytes, seen: list[dict[str, Any]] | None = None) -> httpx2.AsyncClient:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx2.Response(200, content=body, headers=SSE_HEADERS)

    return httpx2.AsyncClient(transport=httpx2.MockTransport(handler))


async def collect(stream: AsyncIterator[ChatChunk]) -> list[ChatChunk]:
    return [chunk async for chunk in stream]


def kinds(chunks: list[ChatChunk]) -> list[str]:
    """The order of events: t(ext), c(all), r(esult)."""
    return ["r" if c.result else "c" if c.tool_call else "t" for c in chunks]


# --- OpenAI and compatible platforms ----------------------------------------------------


def oa(
    content: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    finish: str | None = None,
    usage: dict[str, int] | None = None,
    refusal: str | None = None,
) -> dict[str, Any]:
    delta: dict[str, Any] = {}
    if content is not None:
        delta["content"] = content
    if tools is not None:
        delta["tool_calls"] = tools
    if refusal is not None:
        delta["refusal"] = refusal
    choices = [] if usage else [{"index": 0, "delta": delta, "finish_reason": finish}]
    return {
        "id": "c",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": "gpt-test",
        "choices": choices,
        "usage": usage,
    }


def frag(
    index: int | None = None, id: str | None = None, name: str | None = None, args: str = ""
) -> dict[str, Any]:
    function: dict[str, Any] = {"arguments": args}
    if name is not None:
        function["name"] = name
    out: dict[str, Any] = {"type": "function", "function": function}
    if index is not None:
        out["index"] = index
    if id is not None:
        out["id"] = id
    return out


async def openai_stream(events: list[dict[str, Any] | str]) -> list[ChatChunk]:
    seen: list[dict[str, Any]] = []
    provider = OpenAIProvider(
        "sk-x", http_client=client_for(sse([(None, e) for e in events]), seen)
    )
    try:
        return await collect(provider.stream(REQUEST))
    finally:
        await provider.aclose()
        assert seen[0]["stream"] is True and seen[0]["tools"][0]["function"]["name"] == TOOL.name


USAGE = {"prompt_tokens": 9, "completion_tokens": 4, "total_tokens": 13}


async def test_openai_text_then_tool_call_with_split_arguments() -> None:
    chunks = await openai_stream(
        [
            oa("Let me "),
            oa("check."),
            oa(tools=[frag(0, "call_1", "get_weather", '{"ci')]),
            oa(tools=[frag(0, args='ty": "Alm')]),
            oa(tools=[frag(0, args='aty"}')]),
            oa(finish="tool_calls"),
            oa(usage=USAGE),
            "[DONE]",
        ]
    )
    assert kinds(chunks) == ["t", "t", "c", "r"]
    call = ToolCall("call_1", "get_weather", {"city": "Almaty"})
    assert chunks[2].tool_call == call
    final = chunks[-1].result
    assert final is not None and final.text == "Let me check." and final.tool_calls == (call,)
    assert final.stop_reason == "tool_calls" and final.usage.output_tokens == 4


async def test_openai_two_calls_interleaved_with_text() -> None:
    chunks = await openai_stream(
        [
            oa(tools=[frag(0, "a", "get_weather", '{"city":')]),
            oa(tools=[frag(1, "b", "get_weather", '{"city": "Astana"}')]),
            oa("Checking both."),
            oa(tools=[frag(0, args=' "Almaty"}')]),
            oa(finish="tool_calls"),
            "[DONE]",
        ]
    )
    assert kinds(chunks) == ["t", "c", "c", "r"]
    final = chunks[-1].result
    assert final is not None
    assert [c.tool_call for c in chunks if c.tool_call] == list(final.tool_calls)
    assert final.tool_calls == (
        ToolCall("a", "get_weather", {"city": "Almaty"}),
        ToolCall("b", "get_weather", {"city": "Astana"}),
    )


async def test_compatible_platform_whole_calls_without_index_or_finish_reason() -> None:
    chunks = await openai_stream(
        [
            oa(tools=[frag(None, "x1", "get_weather", '{"city": "Almaty"}')]),
            oa(tools=[frag(None, "x2", "get_weather", '{"city": "Astana"}')]),
            "[DONE]",
        ]
    )
    assert kinds(chunks) == ["c", "c", "r"]
    final = chunks[-1].result
    assert final is not None and [c.id for c in final.tool_calls] == ["x1", "x2"]


async def test_compatible_platform_reusing_index_zero_and_bare_continuations() -> None:
    chunks = await openai_stream(
        [
            oa(tools=[frag(None, None, "get_weather", '{"city"')]),  # no index, no id
            oa(tools=[frag(None, None, None, ': "Almaty"}')]),  # continues the latest call
            oa(tools=[frag(0, "y1", "get_weather", "{}")]),
            oa(tools=[frag(0, "y2", "get_weather", '{"city": "Oral"}')]),  # same index, new id
            oa(finish="stop"),
            "[DONE]",
        ]
    )
    final = chunks[-1].result
    assert final is not None
    assert final.tool_calls == (
        ToolCall("call_0", "get_weather", {"city": "Almaty"}),
        ToolCall("y1", "get_weather", {}),
        ToolCall("y2", "get_weather", {"city": "Oral"}),
    )


async def test_openai_malformed_arguments_do_not_fail_the_stream() -> None:
    chunks = await openai_stream(
        [
            oa(tools=[frag(0, "z", "get_weather", '{"city": ')]),
            oa(tools=[frag(1, "nameless", None, "{}")]),  # nothing to run: dropped
            oa(finish="tool_calls"),
            "[DONE]",
        ]
    )
    final = chunks[-1].result
    assert final is not None
    assert final.tool_calls == (ToolCall("z", "get_weather", {"_raw": '{"city": '}),)


async def test_openai_refusal_streams_as_text() -> None:
    chunks = await openai_stream([oa(refusal="I can't help with that."), oa(finish="stop")])
    final = chunks[-1].result
    assert final is not None and final.text == "I can't help with that." and not final.tool_calls


async def test_openai_error_mid_stream_after_text() -> None:
    events = [oa("Part"), {"error": {"message": "upstream died", "type": "server_error"}}]
    provider = OpenAIProvider("sk-x", http_client=client_for(sse([(None, e) for e in events])))
    got: list[ChatChunk] = []
    with pytest.raises(ProviderError):
        async for chunk in provider.stream(REQUEST):
            got.append(chunk)
    await provider.aclose()
    assert [c.text for c in got] == ["Part"]


async def test_openai_platform_rejecting_tools_with_streaming_is_bad_request() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(400, json={"error": {"message": "stream with tools unsupported"}})

    transport = httpx2.MockTransport(handler)
    provider = OpenAIProvider("sk-x", http_client=httpx2.AsyncClient(transport=transport))
    with pytest.raises(ProviderError) as info:
        await collect(provider.stream(REQUEST))
    await provider.aclose()
    assert info.value.kind == "bad_request"


# --- Anthropic ----------------------------------------------------------------------------


def an_start() -> tuple[str, dict[str, Any]]:
    message: dict[str, Any] = {
        "id": "m",
        "type": "message",
        "role": "assistant",
        "model": "claude-test",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 12, "output_tokens": 1},
    }
    return ("message_start", {"type": "message_start", "message": message})


def an_block(index: int, block: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    event = {"type": "content_block_start", "index": index, "content_block": block}
    return ("content_block_start", event)


def an_delta(index: int, delta: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    return ("content_block_delta", {"type": "content_block_delta", "index": index, "delta": delta})


def an_stop(index: int) -> tuple[str, dict[str, Any]]:
    return ("content_block_stop", {"type": "content_block_stop", "index": index})


def an_end(stop: str) -> list[tuple[str, dict[str, Any]]]:
    delta = {"stop_reason": stop, "stop_sequence": None}
    return [
        (
            "message_delta",
            {"type": "message_delta", "delta": delta, "usage": {"output_tokens": 30}},
        ),
        ("message_stop", {"type": "message_stop"}),
    ]


def tool_block(id: str) -> dict[str, Any]:
    return {"type": "tool_use", "id": id, "name": "get_weather", "input": {}}


async def anthropic_stream(events: list[tuple[str, Any]]) -> list[ChatChunk]:
    seen: list[dict[str, Any]] = []
    provider = AnthropicProvider("sk-ant", http_client=client_for(sse(list(events)), seen))
    try:
        return await collect(provider.stream(REQUEST))
    finally:
        await provider.aclose()
        sent = seen[0]
        assert sent["stream"] is True and sent["tools"][0]["name"] == TOOL.name
        assert sent["cache_control"] == {"type": "ephemeral"}  # prompt caching unchanged


async def test_anthropic_text_then_tool_use_with_split_json() -> None:
    chunks = await anthropic_stream(
        [
            an_start(),
            an_block(0, {"type": "text", "text": ""}),
            an_delta(0, {"type": "text_delta", "text": "Смотрю погоду."}),
            an_stop(0),
            an_block(1, tool_block("tu_1")),
            an_delta(1, {"type": "input_json_delta", "partial_json": '{"city": "Ast'}),
            an_delta(1, {"type": "input_json_delta", "partial_json": 'ana"}'}),
            an_stop(1),
            *an_end("tool_use"),
        ]
    )
    assert kinds(chunks) == ["t", "c", "r"]
    call = ToolCall("tu_1", "get_weather", {"city": "Astana"})
    final = chunks[-1].result
    assert chunks[1].tool_call == call
    assert final is not None and final.text == "Смотрю погоду." and final.tool_calls == (call,)
    assert final.stop_reason == "tool_use"
    assert (final.usage.input_tokens, final.usage.output_tokens) == (12, 30)


async def test_anthropic_two_tools_one_without_input() -> None:
    chunks = await anthropic_stream(
        [
            an_start(),
            an_block(0, tool_block("tu_a")),
            an_delta(0, {"type": "input_json_delta", "partial_json": ""}),
            an_stop(0),
            an_block(1, tool_block("tu_b")),
            an_delta(1, {"type": "input_json_delta", "partial_json": '{"city": "Oral"}'}),
            an_stop(1),
            *an_end("tool_use"),
        ]
    )
    assert kinds(chunks) == ["c", "c", "r"]
    final = chunks[-1].result
    assert final is not None
    assert final.tool_calls == (
        ToolCall("tu_a", "get_weather", {}),
        ToolCall("tu_b", "get_weather", {"city": "Oral"}),
    )


async def test_anthropic_error_mid_stream_after_text() -> None:
    error = {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}
    body = sse(
        [
            an_start(),
            an_block(0, {"type": "text", "text": ""}),
            an_delta(0, {"type": "text_delta", "text": "Нач"}),
            ("error", error),
        ]
    )
    provider = AnthropicProvider("sk-ant", http_client=client_for(body))
    got: list[ChatChunk] = []
    with pytest.raises(ProviderError):
        async for chunk in provider.stream(REQUEST):
            got.append(chunk)
    await provider.aclose()
    assert [c.text for c in got] == ["Нач"]


# --- Gateway: fall back once, never restart a half-streamed answer ------------------------


class ToolsProvider:
    """``stream`` fails as told; ``complete`` answers with text and a tool call."""

    name = "tools"
    CALL = ToolCall("c1", "get_weather", {"city": "Almaty"})

    def __init__(self, error: ProviderError | None, *, after_text: bool = False) -> None:
        self.error, self.after_text = error, after_text
        self.streams = self.completes = 0

    async def aclose(self) -> None:
        return None

    async def list_models(self) -> list[ModelInfo]:
        return []

    async def complete(self, req: ChatRequest) -> ChatResult:
        self.completes += 1
        return ChatResult(text="Whole.", tool_calls=(self.CALL,), usage=Usage(5, 5))

    async def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]:
        self.streams += 1
        if self.after_text:
            yield ChatChunk(text="Half")
        if self.error is not None:
            raise self.error
        yield ChatChunk(tool_call=self.CALL)
        yield ChatChunk(result=ChatResult(text="", tool_calls=(self.CALL,)))


def tools_gateway(provider: ToolsProvider) -> Any:
    gateway, _sleeps = gateway_with(provider)  # type: ignore[arg-type]
    return gateway


async def test_gateway_falls_back_once_when_tools_cannot_stream() -> None:
    provider = ToolsProvider(ProviderError("bad_request", "tools + stream unsupported"))
    chunks = await collect(tools_gateway(provider).stream(target(), REQUEST))
    assert (provider.streams, provider.completes) == (1, 1)
    assert kinds(chunks) == ["t", "c", "r"]
    assert chunks[1].tool_call == ToolsProvider.CALL


async def test_gateway_does_not_fall_back_without_tools() -> None:
    provider = ToolsProvider(ProviderError("bad_request"))
    plain = ChatRequest(model="m", messages=REQUEST.messages)
    with pytest.raises(ProviderError):
        await collect(tools_gateway(provider).stream(target(), plain))
    assert provider.completes == 0


async def test_gateway_never_restarts_a_half_streamed_answer() -> None:
    provider = ToolsProvider(ProviderError("bad_request"), after_text=True)
    got: list[ChatChunk] = []
    with pytest.raises(ProviderError):
        async for chunk in tools_gateway(provider).stream(target(), REQUEST):
            got.append(chunk)
    assert [c.text for c in got] == ["Half"] and provider.completes == 0


async def test_gateway_skips_streaming_for_a_model_marked_stream_tools_false() -> None:
    provider = ToolsProvider(None)
    chunks = await collect(
        tools_gateway(provider).stream(target(params={"stream_tools": False}), REQUEST)
    )
    assert (provider.streams, provider.completes) == (0, 1)
    assert kinds(chunks) == ["t", "c", "r"]


async def test_gateway_streams_tool_calls_when_the_platform_can() -> None:
    provider = ToolsProvider(None)
    chunks = await collect(tools_gateway(provider).stream(target(), REQUEST))
    assert (provider.streams, provider.completes) == (1, 0)
    assert kinds(chunks) == ["c", "r"]


# --- Mock directive -------------------------------------------------------------------------


async def test_mock_tool_directive_streams_text_then_calls_then_answers() -> None:
    mock = MockProvider(chunk_delay=0)
    ask = ChatMessage("user", 'Погода? [[mock:tool:get_weather:{"city": "Almaty"}]]')
    chunks = await collect(mock.stream(ChatRequest(model="m", messages=(ask,), tools=(TOOL,))))
    call = ToolCall("mock_call_0", "get_weather", {"city": "Almaty"})
    assert kinds(chunks)[-2:] == ["c", "r"] and set(kinds(chunks)[:-2]) == {"t"}
    final = chunks[-1].result
    assert final is not None and final.tool_calls == (call,)
    after = ChatRequest(
        model="m",
        messages=(
            ask,
            ChatMessage("assistant", final.text, tool_calls=(call,)),
            ChatMessage("tool", "+3°C", tool_call_id=call.id),
        ),
        tools=(TOOL,),
    )
    done = (await collect(mock.stream(after)))[-1].result
    assert done is not None and not done.tool_calls and "+3°C" in done.text
