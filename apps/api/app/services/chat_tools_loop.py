"""The tool loop of a chat answer (Memory v3): stream a step; if the model called memory
tools, run them (``memory/chat_tools.py``), add its call and the results to the
conversation, and stream the next step — at most CHAT_MEMORY_TOOL_STEPS steps. Text of all
steps forms one answer. Used by the web chat (streamed) and Telegram (one call a step)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, replace
from typing import Any

from app.memory.chat_tools import ChatMemory, Outcome
from app.providers.base import ChatChunk, ChatMessage, ChatRequest, ChatResult, ToolCall, Usage

StepStream = Callable[[ChatRequest], AsyncIterator[ChatChunk]]
RunCall = Callable[[ToolCall], Awaitable[Outcome]]


def add_usage(a: Usage, b: Usage) -> Usage:
    def plus(x: int | None, y: int | None) -> int | None:
        return None if x is None and y is None else (x or 0) + (y or 0)

    return Usage(
        input_tokens=plus(a.input_tokens, b.input_tokens),
        output_tokens=plus(a.output_tokens, b.output_tokens),
        cache_write_tokens=plus(a.cache_write_tokens, b.cache_write_tokens),
        cache_read_tokens=plus(a.cache_read_tokens, b.cache_read_tokens),
    )


async def _nothing(*_: Any) -> None:
    return None


@dataclass
class Hooks:
    on_text: Callable[[str], Awaitable[None]] = _nothing
    on_op: Callable[[dict[str, Any]], Awaitable[None]] = _nothing
    # A step that ended in tool calls, before the next one starts: (its result, next request).
    on_step: Callable[[ChatResult, ChatRequest], Awaitable[None]] = _nothing


async def answer(
    stream: StepStream,
    request: ChatRequest,
    memory: ChatMemory | None,
    run_call: RunCall,
    max_steps: int,
    hooks: Hooks,
) -> ChatResult | None:
    """The last step's result, with the text of every step (None: the stream gave none).
    Its ``tool_calls`` are non-empty only when the step limit stopped the loop."""
    messages = list(request.messages)
    said: list[str] = []
    step_request = request
    result: ChatResult | None = None
    for step in range(1, max_steps + 1):
        result = None
        parts: list[str] = []
        async for chunk in stream(step_request):
            if chunk.text:
                if not parts and said and not said[-1][-1:].isspace():
                    said.append("\n\n")  # steps read as paragraphs of one answer
                    await hooks.on_text("\n\n")
                parts.append(chunk.text)
                said.append(chunk.text)
                await hooks.on_text(chunk.text)
            if chunk.result is not None:
                result = chunk.result
        if result is None or not result.tool_calls or memory is None or step == max_steps:
            break
        messages.append(
            ChatMessage(role="assistant", content="".join(parts), tool_calls=result.tool_calls)
        )
        for call in result.tool_calls:
            outcome = await run_call(call)
            if outcome.op is not None:
                await hooks.on_op(outcome.op)
            messages.append(
                ChatMessage(
                    role="tool",
                    content=outcome.content,
                    tool_call_id=call.id,
                    is_error=outcome.is_error,
                )
            )
        step_request = replace(request, messages=tuple(messages))
        await hooks.on_step(result, step_request)
    if result is not None and step_request is not request:
        result = replace(result, text="".join(said))
    return result
