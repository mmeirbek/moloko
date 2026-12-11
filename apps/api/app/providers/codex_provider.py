"""Provider kind ``codex``: the models of the owner's ChatGPT plan through Codex (service
`codex`). Agents' tasks with these models run in the task's workspace (runtimes/codex_run.py);
a chat answer runs too (owner: «кодекс модели не работают» — the chat's default was a Codex
model): the conversation goes to Codex as one prompt in a scratch folder of its own, with the
pictures the owner attached as image inputs, and its reply streams back message by message
(Codex streams whole messages, not tokens). Only a chat answer (``ChatRequest.chat``) gets
Codex's own tools and moloko's GitHub reads over MCP (``req.remote_tools``); every other
request (a plan, a summary, memory) is a plain reply without a shell."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from app.codex.client import CodexClient
from app.core.config import Settings
from app.providers.base import (
    ChatChunk,
    ChatRequest,
    ChatResult,
    ImagePart,
    ModelInfo,
    ProviderError,
    Usage,
)

# Under the workspaces volume, which both the backend and the codex service mount.
CHAT_FOLDER = ".codex-chat"
# A chat answer does not wait long for an agent's Codex task to finish (one run at a time).
CHAT_WAIT_SECONDS = 90


# Pictures sent to a CLI in one chat answer: at most this many base64 characters, the newest
# kept first (the services' body limit is 32 MB; Anthropic's request limit is 32 MB too).
CLI_IMAGE_BUDGET = 20_000_000


def chat_prompt(
    req: ChatRequest, image_budget: int = CLI_IMAGE_BUDGET
) -> tuple[str, tuple[ImagePart, ...]]:
    """The conversation as one prompt (the CLIs keep no history of a chat between calls) and
    the pictures that go with it. The chat already chose which pictures the model sees (the
    new message's and the last few of the conversation, CHAT_CONTEXT_IMAGES); they are
    numbered in the text where they were attached and sent after it as images, in order;
    when they exceed ``image_budget`` the oldest are left out."""
    sent: set[tuple[int, int]] = set()
    room = image_budget
    for mi in range(len(req.messages) - 1, -1, -1):
        m = req.messages[mi]
        if m.role != "user":
            continue
        for ii in range(len(m.images) - 1, -1, -1):
            size = len(m.images[ii].data_b64)
            if size <= room:
                sent.add((mi, ii))
                room -= size
    lines = [req.system.strip(), ""] if req.system else []
    lines.append(
        "Answer the owner's last message in this conversation as a helpful assistant. Do not "
        "change files unless the owner asks for it."
    )
    images: list[ImagePart] = []
    for mi, m in enumerate(req.messages):
        if m.role not in ("user", "assistant") or not (m.content.strip() or m.images):
            continue
        who = "Owner" if m.role == "user" else "You"
        numbers: list[str] = []
        missing = 0
        for ii, image in enumerate(m.images):
            if (mi, ii) in sent:
                images.append(image)
                numbers.append(str(len(images)))
            else:
                missing += 1
        note = ""
        if numbers:
            note += f" [attached picture {', '.join(numbers)}: see the images after the text]"
        if missing:
            note += f" [attached {missing} picture(s) that are not sent again]"
        lines.append(f"\n{who}:{note}\n{m.content.strip()}")
    return "\n".join(lines), tuple(images)


class CodexProvider:
    name = "codex"

    def __init__(self, settings: Settings) -> None:
        self._client = CodexClient(settings)
        self._folder = Path(settings.workspace_root) / CHAT_FOLDER

    async def list_models(self) -> list[ModelInfo]:
        return await self._client.models()

    async def complete(self, req: ChatRequest) -> ChatResult:
        result: ChatResult | None = None
        async for chunk in self.stream(req):
            result = chunk.result or result
        if result is None:
            raise ProviderError("unknown", "Codex gave no answer", provider="codex")
        return result

    async def stream(self, req: ChatRequest) -> AsyncIterator[ChatChunk]:
        # moloko's own tools reach a chat answer over MCP (GitHub reads); a request that is not
        # a chat answer (a plan, a summary, memory) is a plain reply without Codex's tools
        self._folder.mkdir(parents=True, exist_ok=True)
        texts: list[str] = []
        usage = Usage()
        completed = False
        prompt, images = chat_prompt(req)
        async for event in self._client.run(
            cwd=CHAT_FOLDER,
            prompt=prompt,
            images=images,
            model=req.model,
            thread_id=None,
            wait_seconds=CHAT_WAIT_SECONDS,
            own_tools=req.chat,
            mcp=req.remote_tools if req.chat else None,
        ):
            kind = event.get("type")
            raw_item = event.get("item")
            item: dict[str, Any] = raw_item if isinstance(raw_item, dict) else {}
            if (
                kind == "item.completed"
                and item.get("type") == "agent_message"
                and item.get("text")
            ):
                text = str(item["text"])
                yield ChatChunk(text=("\n\n" if texts else "") + text)
                texts.append(text)
            elif kind == "turn.completed":
                completed = True
                raw = event.get("usage") or {}
                usage = Usage(
                    input_tokens=int(raw.get("input_tokens") or 0),
                    output_tokens=int(raw.get("output_tokens") or 0),
                )
            elif kind in ("turn.failed", "error"):
                from app.runtimes.codex_run import failure

                error = event.get("error") if kind == "turn.failed" else event
                raise failure(str((error or {}).get("message", "Codex failed")))
        if not completed and not texts:
            raise ProviderError("unavailable", "Codex stopped without an answer", provider="codex")
        yield ChatChunk(
            result=ChatResult(
                text="\n\n".join(texts), usage=usage, stop_reason="end_turn", model=req.model
            )
        )

    async def aclose(self) -> None:
        return None
