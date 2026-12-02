"""Provider kind ``claude_code``: Claude models through the owner's own Claude subscription in
Claude Code (service `claude-code`, owner's decision 2026-12-02). Agents' tasks with these models
run in the task's workspace (runtimes/claude_run.py). A chat answer works too: the conversation
goes to Claude Code as one prompt in a scratch folder of its own, and its reply comes back
message by message."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

from app.claude_code.client import PROVIDER, ClaudeCodeClient
from app.core.config import Settings
from app.providers.base import ChatChunk, ChatRequest, ChatResult, ModelInfo, ProviderError
from app.providers.codex_provider import chat_prompt

CHAT_FOLDER = ".claude-chat"
CHAT_WAIT_SECONDS = 90


class ClaudeCodeProvider:
    name = PROVIDER

    def __init__(self, settings: Settings) -> None:
        self._client = ClaudeCodeClient(settings)
        self._folder = Path(settings.workspace_root) / CHAT_FOLDER
        self._models = settings.claude_code_models

    async def list_models(self) -> list[ModelInfo]:
        status = await self._client.status()
        if not status.reachable:
            raise ProviderError("unavailable", "the claude-code service is not reachable")
        if not status.logged_in:
            raise ProviderError("auth_failed", "Claude Code is not signed in", provider=PROVIDER)
        return [ModelInfo(id=m, display_name=f"Claude Code · {m}") for m in self._models]

    async def complete(self, req: ChatRequest) -> ChatResult:
        result: ChatResult | None = None
        async for chunk in self.stream(req):
            result = chunk.result or result
        if result is None:
            raise ProviderError("unknown", "Claude Code gave no answer", provider=PROVIDER)
        return result

    async def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]:
        from app.runtimes.claude_run import failure, usage_of

        self._folder.mkdir(parents=True, exist_ok=True)
        texts: list[str] = []
        async for event in self._client.run(
            cwd=CHAT_FOLDER,
            prompt=chat_prompt(req),
            model=req.model,
            session_id=None,
            wait_seconds=CHAT_WAIT_SECONDS,
        ):
            if event.get("type") == "assistant":
                message = event.get("message") if isinstance(event.get("message"), dict) else {}
                for block in (message or {}).get("content") or []:
                    if (
                        isinstance(block, dict)
                        and block.get("type") == "text"
                        and block.get("text")
                    ):
                        text = str(block["text"])
                        yield ChatChunk(text=("\n\n" if texts else "") + text)
                        texts.append(text)
            elif event.get("type") == "result":
                if event.get("is_error") or event.get("subtype") != "success":
                    errors = event.get("errors") or [event.get("result") or event.get("subtype")]
                    raise failure("; ".join(str(e) for e in errors if e) or "Claude Code failed")
                yield ChatChunk(
                    result=ChatResult(
                        text=str(event.get("result") or "\n\n".join(texts)),
                        usage=usage_of(event.get("usage") or {}),
                        stop_reason="end_turn",
                        model=req.model,
                    )
                )
                return
        raise ProviderError(
            "unavailable", "Claude Code stopped without an answer", provider=PROVIDER
        )

    async def aclose(self) -> None:
        return None
