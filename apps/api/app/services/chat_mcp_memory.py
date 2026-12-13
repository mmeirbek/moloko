"""The memory and day-planner tools of a Claude Code chat answer, over moloko's MCP endpoint
(``api/v1/chat_mcp.py``).

Claude Code runs its own agent, so the answer's tools cannot ride in moloko's tool loop. The
backend binds the answer's ``ChatMemory`` (owner, chat, the message answered, the answer's
message, the facts numbered in its prompt, search only or also write) to the answer's key: it
is kept in Valkey under the key's nonce for the key's lifetime. The model only holds the key,
which is signed, so it cannot change what the key is bound to. Every call goes through the
chat's own dispatcher (``memory/chat_tools.py``): the same consent rules, limits, ``memory_ops``
and audit rows, and undo. Valkey holds only this per-answer state; what a call changed is in
PostgreSQL.
"""

from __future__ import annotations

import asyncio
import json
import uuid
import weakref
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.memory import chat_tools
from app.providers.base import ToolCall
from app.providers.gateway import ModelGateway
from app.services import chat_github

_PREFIX = "moloko:chat-mcp:"
# One call at a time per answer: a call reads, changes and stores the answer's state. The API
# is one process (docs/decisions.md), so an in-process lock is enough.
_locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()


def _dump(mem: chat_tools.ChatMemory) -> str:
    return json.dumps(
        {
            "user_id": str(mem.user_id),
            "conversation_id": str(mem.conversation_id),
            "owner_message_id": str(mem.owner_message_id),
            "facts": {str(n): str(i) for n, i in mem.facts.items()},
            "writes_offered": mem.writes_offered,
            "message_id": str(mem.message_id) if mem.message_id else None,
            "github": mem.github,
            "writes": mem.writes,
            "ops": mem.ops,
            "op_ids": [str(i) for i in mem.op_ids],
        }
    )


def _load(raw: str) -> chat_tools.ChatMemory:
    data: dict[str, Any] = json.loads(raw)
    return chat_tools.ChatMemory(
        user_id=uuid.UUID(data["user_id"]),
        conversation_id=uuid.UUID(data["conversation_id"]),
        owner_message_id=uuid.UUID(data["owner_message_id"]),
        facts={int(n): uuid.UUID(i) for n, i in data["facts"].items()},
        writes_offered=bool(data["writes_offered"]),
        message_id=uuid.UUID(data["message_id"]) if data["message_id"] else None,
        github=bool(data["github"]),
        writes=int(data["writes"]),
        ops=list(data["ops"]),
        op_ids=[uuid.UUID(i) for i in data["op_ids"]],
    )


def _ttl(settings: Settings) -> int:
    # Longer than the key: Telegram reads what the answer did after it ends.
    return settings.chat_mcp_token_ttl_seconds * 2


async def bind(redis: Redis, settings: Settings, mem: chat_tools.ChatMemory) -> str:
    """A key for one answer that opens its memory and planner tools (and GitHub's reads when
    ``mem.github``)."""
    key = chat_github.mint_key(settings, mem.user_id)
    read = chat_github.read_key(settings, key)
    assert read is not None
    await redis.set(_PREFIX + read[1], _dump(mem), ex=_ttl(settings))
    return key


async def bound(redis: Redis, user_id: uuid.UUID, nonce: str) -> chat_tools.ChatMemory | None:
    """The answer a key is bound to; None for a GitHub-only key or one that ran out."""
    raw = await redis.get(_PREFIX + nonce)
    if raw is None:
        return None
    mem = _load(raw)
    return mem if mem.user_id == user_id else None


async def after_answer(redis: Redis, settings: Settings, key: str) -> chat_tools.ChatMemory | None:
    """What the answer did with its tools (Telegram saves its answer afterwards); the binding
    ends here."""
    read = chat_github.read_key(settings, key, now=0)  # also after the key ran out
    if read is None:
        return None
    mem = await bound(redis, *read)
    await redis.delete(_PREFIX + read[1])
    return mem


async def call(
    redis: Redis,
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    nonce: str,
    name: str,
    arguments: dict[str, Any],
) -> chat_tools.Outcome | None:
    """Run one call of the answer bound to ``nonce`` through the chat's dispatcher; None when
    the binding is gone."""
    lock = _locks.get(nonce)
    if lock is None:
        lock = _locks[nonce] = asyncio.Lock()
    async with lock:
        mem = await bound(redis, user_id, nonce)
        if mem is None:
            return None
        request = ToolCall(f"mcp-{uuid.uuid4().hex[:8]}", name, arguments)
        outcome = await chat_tools.run(sessionmaker, gateway, settings, mem, request)
        await redis.set(_PREFIX + nonce, _dump(mem), keepttl=True)
    return outcome
