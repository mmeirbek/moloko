"""Deterministic offline provider for tests, CI and demos (no network, no cost).

Enabled only with ENABLE_MOCK_PROVIDER=true. Behaviour is driven by the last user
message, so tests can steer it:

* ``[[mock:error:<kind>]]``  raise ProviderError(<kind>) (e.g. rate_limited, auth_failed)
* ``[[mock:slow]]``          stream slowly / answer after 3 s (cancellation, live-status tests)
* ``[[mock:sleep:N]]``       answer after N seconds (max 60)
* ``[[mock:tool:<name>:<json>]]``  the echo, then a call of tool <name> with the JSON object
  as arguments (once: after the tool's result it answers with the echo alone)
* anything else              "Echo: <message>"

Pictures in the request are described in a last line ("[saw 2 pictures: image/png 10x10,
…]") and billed like a real vision model (``image_tokens``), so tests can check both.

Agent-related behaviours (planning, tool calls) are added by ``scripted_reply``
handlers registered from the agent modules, so the mock never hardcodes their prompts.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from typing import cast

from app.providers.base import (
    ERROR_MESSAGES,
    ChatChunk,
    ChatRequest,
    ChatResult,
    ErrorKind,
    ModelInfo,
    ProviderError,
    ToolCall,
    Usage,
    image_tokens,
)

MOCK_MODELS = (ModelInfo("mock-fast", "Mock Fast"), ModelInfo("mock-smart", "Mock Smart"))
_ERROR_RE = re.compile(r"\[\[mock:error:([a-z_]+)\]\]")
_SLEEP_RE = re.compile(r"\[\[mock:sleep:(\d+(?:\.\d+)?)\]\]")
_TOOL_RE = re.compile(r"\[\[mock:tool:([A-Za-z0-9_\-]+):(\{.*?\})\]\]", re.DOTALL)
# [[mock:tools]][["fs_write", {"path": "a", "content": "b"}], ["fs_read", {"path": "a"}]]
#   [[/mock:tools]]
# → one tool call per turn, then a final answer that quotes the last tool result.
_TOOLS_RE = re.compile(r"\[\[mock:tools\]\](.*?)\[\[/mock:tools\]\]", re.DOTALL)

# Handlers registered by other modules (e.g. the orchestrator) to script replies.
ScriptedHandler = Callable[[ChatRequest], ChatResult | None]
_handlers: list[ScriptedHandler] = []


def register_scripted_handler(handler: ScriptedHandler) -> None:
    if handler not in _handlers:
        _handlers.append(handler)


# Saved memory and recent work open an agent's first message as fenced data, and the clock
# and memory open the chat message being answered; their text (an earlier [[mock:…]]
# marker too) must never script this request.
_CONTEXT_RE = re.compile(r"<(memory|work)\b[^>]*>.*?</\1>", re.DOTALL)


def own_text(text: str) -> str:
    from app.memory.prompt import MESSAGE_FOLLOWS

    _, follows, message = text.rpartition(f"\n{MESSAGE_FOLLOWS}\n")
    return _CONTEXT_RE.sub("", message if follows else text)


def last_user_text(req: ChatRequest) -> str:
    for m in reversed(req.messages):
        if m.role == "user":
            return own_text(m.content)
    return ""


def _count_words(text: str) -> int:
    return len(text.split())


def _usage(req: ChatRequest, reply: str) -> Usage:
    return Usage(
        input_tokens=sum(_count_words(m.content) for m in req.messages)
        + sum(image_tokens(i) for m in req.messages for i in m.images),
        output_tokens=_count_words(reply),
    )


def seen_pictures(req: ChatRequest) -> str:
    """The pictures this request carries, described (empty when there are none)."""
    from app.services.images import image_size

    seen = []
    for img in (i for m in req.messages for i in m.images):
        size = image_size(base64.b64decode(img.data_b64[:87_384] or ""), img.media_type)
        seen.append(f"{img.media_type} {size[0]}x{size[1]}" if size else img.media_type)
    return f"\n[saw {len(seen)} pictures: {', '.join(seen)}]" if seen else ""


def _scripted_tools(req: ChatRequest) -> ChatResult | None:
    first = next((own_text(m.content) for m in req.messages if m.role == "user"), "")
    match = _TOOLS_RE.search(first)
    if not match:
        return None
    try:
        steps = [(str(name), dict(args)) for name, args in json.loads(match.group(1))]
    except (ValueError, TypeError):
        return ChatResult(text="Mock: invalid [[mock:tools]] script.")
    turn = sum(1 for m in req.messages if m.role == "assistant")
    if turn < len(steps):
        name, args = steps[turn]
        return ChatResult(text="", tool_calls=(ToolCall(f"mock_{turn}", name, args),))
    results = [m.content for m in req.messages if m.role == "tool"]
    return ChatResult(
        text="Mock done. Last tool result:\n"
        + (results[-1] if results else "(none)")
        + seen_pictures(req)
    )


def _directed_tool_call(req: ChatRequest, text: str) -> ToolCall | None:
    """``[[mock:tool:<name>:<json>]]`` in the newest user message, not yet answered by a tool."""
    match = _TOOL_RE.search(text)
    if match is None or (req.messages and req.messages[-1].role == "tool"):
        return None
    try:
        args = json.loads(match.group(2))
    except ValueError:
        args = {"_raw": match.group(2)}
    return ToolCall("mock_tool_0", match.group(1), args if isinstance(args, dict) else {})


# Synonyms so the offline "semantic" search finds related words in tests and demos.
_SYNONYMS = {
    "milk": "молоко",
    "молочный": "молоко",
    "dairy": "молоко",
    "cow": "корова",
    "коровы": "корова",
    "price": "цена",
    "cost": "цена",
    "стоимость": "цена",
    "тариф": "цена",
}


def mock_vector(text: str, dims: int) -> list[float]:
    """Deterministic embedding: hashed words (with a tiny synonym table), L2-normalised."""
    import hashlib
    import math
    import re as _re

    vec = [0.0] * dims
    for word in _re.findall(r"\w+", text.lower()):
        word = _SYNONYMS.get(word, word)
        h = int(hashlib.sha256(word.encode()).hexdigest()[:8], 16)
        vec[h % dims] += 1.0 if (h >> 8) & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class MockProvider:
    name = "mock"

    def __init__(self, *, chunk_delay: float = 0.01) -> None:
        self.chunk_delay = chunk_delay

    async def aclose(self) -> None:
        return None

    async def list_models(self) -> list[ModelInfo]:
        return list(MOCK_MODELS)

    def _reply(self, req: ChatRequest) -> ChatResult:
        text = last_user_text(req)
        match = _ERROR_RE.search(text)
        if match:
            kind = match.group(1)
            raise ProviderError(
                cast(ErrorKind, kind if kind in ERROR_MESSAGES else "unknown"), provider="mock"
            )
        for handler in _handlers:
            scripted = handler(req)
            if scripted is not None:
                return scripted
        tools = _scripted_tools(req)
        if tools is not None:
            return replace(tools, usage=_usage(req, tools.text))
        call = _directed_tool_call(req, text)
        reply = f"Echo: {_TOOL_RE.sub('', text).replace('[[mock:slow]]', '').strip()}"
        reply += seen_pictures(req)
        return ChatResult(
            text=reply,
            tool_calls=(call,) if call else (),
            usage=_usage(req, reply),
            stop_reason="tool_use" if call else "end_turn",
            model=req.model,
        )

    async def transcribe(
        self, audio: bytes, filename: str, model: str, language: str | None = None
    ) -> tuple[str, Usage | None]:
        """Offline stand-in: a fixed phrase, so tests can check the round trip."""
        if not audio:
            raise ProviderError("bad_request", "empty audio", provider="mock")
        text = "Привет, moloko" if (language or "ru").startswith("ru") else "Hello, moloko"
        return text, Usage(input_tokens=len(audio), output_tokens=_count_words(text))

    async def speak(
        self, text: str, model: str, voice: str, instructions: str | None = None
    ) -> bytes:
        """Offline stand-in: a few bytes that start like an MP3 file."""
        if not text.strip():
            raise ProviderError("bad_request", "empty text", provider="mock")
        return b"ID3" + f"mock:{voice}:{len(text)}".encode()

    async def embed(
        self, texts: list[str], model: str, dimensions: int | None = None
    ) -> tuple[list[list[float]], int | None]:
        return [mock_vector(t, dimensions or 256) for t in texts], sum(
            _count_words(t) for t in texts
        )

    async def complete(self, req: ChatRequest) -> ChatResult:
        user_text = " ".join(own_text(m.content) for m in req.messages if m.role == "user")
        sleep = _SLEEP_RE.search(user_text)
        if sleep:
            await asyncio.sleep(min(float(sleep.group(1)), 60.0))
        elif "[[mock:slow]]" in user_text:
            await asyncio.sleep(3.0)  # lets tests observe a running agent
        return self._reply(req)

    async def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]:
        result = self._reply(req)
        delay = 0.25 if "[[mock:slow]]" in last_user_text(req) else self.chunk_delay
        words = result.text.split(" ")
        for i, word in enumerate(words):
            await asyncio.sleep(delay)
            yield ChatChunk(text=word if i == 0 else " " + word)
        for call in result.tool_calls:
            yield ChatChunk(tool_call=call)
        yield ChatChunk(result=result)
