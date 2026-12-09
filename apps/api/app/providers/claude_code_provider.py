"""Provider kind ``claude_code``: the models of the owner's Claude plan through Claude Code
(service `claude-code`, issue #63). Agents' tasks with these models run in the task's workspace
(runtimes/claude_code_run.py). A chat answer works too, as with Codex: the conversation goes to
Claude Code as one prompt in a scratch folder of its own, and its text streams as it is written.
The pictures the chat chose for the model (the new message's and the last few of the
conversation) go with it as image blocks of the same user message (``--input-format
stream-json``), so the model sees them as it would through the API. A spoken answer (voice mode)
runs without tools at low effort in a process started ahead, pictures included
(claude_code_service/server.py). moloko's own tools reach a chat answer over MCP
(``req.remote_tools``: GitHub reads, services/chat_github.py), never through the CLI's
environment. The models are the CLI's own aliases (CLAUDE_CODE_MODELS)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from app.claude_code.client import PROVIDER, ClaudeCodeClient
from app.core.config import Settings
from app.providers.base import ChatChunk, ChatRequest, ChatResult, ModelInfo, ProviderError, Usage
from app.providers.codex_provider import chat_prompt

# Under the workspaces volume, which both the backend and the claude-code service mount.
CHAT_FOLDER = ".claude-code-chat"
# A chat answer does not wait long for an agent's task to finish (one run at a time).
CHAT_WAIT_SECONDS = 90
# A spoken answer has its own line; it waits only for the answer before it to stop.
VOICE_WAIT_SECONDS = 20
_NAMES = {"sonnet": "Claude Sonnet", "opus": "Claude Opus", "haiku": "Claude Haiku"}


class ClaudeCodeProvider:
    name = PROVIDER

    def __init__(self, settings: Settings) -> None:
        self._client = ClaudeCodeClient(settings)
        self._models = list(settings.claude_code_models)
        self._folder = Path(settings.workspace_root) / CHAT_FOLDER

    async def list_models(self) -> list[ModelInfo]:
        status = await self._client.status()
        if status.state in ("off", "unreachable"):
            raise ProviderError("unavailable", "the claude-code service", provider=PROVIDER)
        if status.state == "not_signed_in":
            raise ProviderError("auth_failed", "Claude Code is not signed in", provider=PROVIDER)
        return [
            ModelInfo(id=m, display_name=f"{_NAMES.get(m, m.capitalize())} (Claude Code)")
            for m in self._models
        ]

    async def complete(self, req: ChatRequest) -> ChatResult:
        result: ChatResult | None = None
        async for chunk in self.stream(req):
            result = chunk.result or result
        if result is None:
            raise ProviderError("unknown", "Claude Code gave no answer", provider=PROVIDER)
        return result

    async def warm(self, model: str) -> bool:
        self._folder.mkdir(parents=True, exist_ok=True)
        return await self._client.warm(cwd=CHAT_FOLDER, model=model)

    async def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]:
        from app.runtimes.claude_code_run import StreamReader, failure, usage_of

        self._folder.mkdir(parents=True, exist_ok=True)
        reader = StreamReader()
        texts: list[str] = []  # whole messages (an older CLI streams nothing else)
        streamed: list[str] = []  # text blocks as they were written
        prompt, images = chat_prompt(req)
        async for event in self._client.run(
            cwd=CHAT_FOLDER,
            prompt=prompt,
            images=images,
            model=req.model,
            session_id=None,
            wait_seconds=VOICE_WAIT_SECONDS if req.voice else CHAT_WAIT_SECONDS,
            partial=True,
            fast=req.voice,
            own_tools=req.chat,
            mcp=None if req.voice else req.remote_tools,
        ):
            if event.get("type") == "moloko.refused":
                raise ProviderError("auth_failed", str(event.get("message")), provider=PROVIDER)
            delta = _text_delta(event)
            if delta is not None:
                if delta == "":  # a new text block starts
                    if streamed:
                        streamed.append("\n\n")
                        yield ChatChunk(text="\n\n")
                    continue
                streamed.append(delta)
                yield ChatChunk(text=delta)
                continue
            for what, payload in reader.feed(event):
                if what == "message":
                    if not streamed:
                        yield ChatChunk(text=("\n\n" if texts else "") + payload["text"])
                    texts.append(payload["text"])
        result = reader.result
        if result is not None and result.get("is_error"):
            raise failure(
                str(result.get("result") or "Claude Code failed"), result.get("api_error_status")
            )
        if result is None and not texts and not streamed:
            raise ProviderError(
                "unavailable", "Claude Code stopped without an answer", provider=PROVIDER
            )
        usage = usage_of(result.get("usage") or {}) if result else Usage()
        text = "".join(streamed) if streamed else "\n\n".join(texts)
        yield ChatChunk(
            result=ChatResult(text=text, usage=usage, stop_reason="end_turn", model=req.model)
        )

    async def aclose(self) -> None:
        return None


def _text_delta(event: dict[str, Any]) -> str | None:
    """A partial message's text (``--include-partial-messages``): the new characters, "" when
    a text block starts, None for anything else."""
    if event.get("type") != "stream_event":
        return None
    inner = event.get("event")
    if not isinstance(inner, dict):
        return None
    if inner.get("type") == "content_block_start":
        block = inner.get("content_block")
        return "" if isinstance(block, dict) and block.get("type") == "text" else None
    delta = inner.get("delta")
    if not isinstance(delta, dict) or inner.get("type") != "content_block_delta":
        return None
    return (str(delta.get("text") or "") or None) if delta.get("type") == "text_delta" else None
