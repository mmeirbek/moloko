"""How a chat answer's prompt is laid out. Pure functions, so the chat, Telegram and evals
build exactly the same text.

The system part holds only moloko's instructions (role, the owner's form of address,
hand-off rule…). Memory is untrusted, so it never goes there: the clock and the DATA blocks
(what moloko knows about the owner: profile, facts, episodes; the summary of older
messages; recall from other chats) open the message being answered instead. That also keeps
the system part and the earlier messages a stable prefix for prompt caching: what changes
from turn to turn (the clock, recall) sits at the end."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.memory.context import OwnerContext
from app.services.usage import get_budget, zone


@dataclass(frozen=True)
class ChatPrompt:
    instructions: str | None
    now: datetime  # aware, in the owner's time zone
    owner: str = ""  # memory.context: profile + facts + episodes
    summary: str = ""  # chat_memory.summary_block(...)
    recall: str = ""  # chat_memory.recall_block(...)[0]


def clock_line(now: datetime) -> str:
    return (
        f"Current date and time for the owner: {now.strftime('%A, %d %B %Y, %H:%M')} "
        f"({now.tzname() or 'UTC'})."
    )


# Our text: where the data ends and the message being answered begins.
MESSAGE_FOLLOWS = "The message to answer:"


def compose(prompt: ChatPrompt) -> tuple[str | None, str]:
    """``(system, context)``: the instructions (None when there are none), and the clock
    with the fenced data, which opens the message being answered (``with_context``)."""
    system = (prompt.instructions or "").strip() or None
    parts = [clock_line(prompt.now), prompt.owner, prompt.summary, prompt.recall]
    return system, "\n\n".join(p.strip() for p in parts if p and p.strip())


def with_context(context: str, message: str) -> str:
    """The message being answered, opened by the clock and the fenced data. Only in the
    request: the stored message stays the owner's own words."""
    return f"{context}\n\n{MESSAGE_FOLLOWS}\n{message}" if context else message


@dataclass(frozen=True)
class BuiltPrompt:
    system: str | None  # moloko's instructions only
    context: str  # the clock and the fenced data: opens the message being answered
    owner: OwnerContext  # what the prompt shows about the owner (for messages.memory_used)
    recall: list[dict[str, Any]] = field(default_factory=list)  # recall sources, with n

    def message(self, text: str) -> str:
        """``text`` (the message being answered) opened by the context."""
        return with_context(self.context, text)

    def used(self) -> dict[str, Any]:
        """``messages.memory_used`` of the answer."""
        return self.owner.used(self.recall)


async def owner_now(db: AsyncSession, user_id: uuid.UUID, now: datetime | None = None) -> datetime:
    """Now in the owner's time zone: the one set for check-ins, else the one for the monthly
    budget, else UTC."""
    from app.outreach.settings import get_settings

    tz = (await get_settings(db, user_id)).timezone
    if tz == "UTC":
        tz = (await get_budget(db, user_id)).timezone
    return (now or datetime.now(UTC)).astimezone(zone(tz))
