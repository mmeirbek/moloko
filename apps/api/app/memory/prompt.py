"""How a chat answer's system prompt is laid out. Pure functions, so the chat, Telegram and
evals build exactly the same text.

Order: instructions (role, address, hand-off rule), the clock, then DATA blocks: what moloko
knows about the owner (profile, facts, episodes), the summary of older messages, and recall
from other chats. Everything after the clock is fenced untrusted data."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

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


def compose(prompt: ChatPrompt) -> str:
    instructions = "\n\n".join(p for p in (prompt.instructions, clock_line(prompt.now)) if p)
    parts = [instructions, prompt.owner, prompt.summary, prompt.recall]
    return "\n\n".join(p.strip() for p in parts if p and p.strip())


async def owner_now(db: AsyncSession, user_id: uuid.UUID, now: datetime | None = None) -> datetime:
    """Now in the owner's time zone: the one set for check-ins, else the one for the monthly
    budget, else UTC."""
    from app.outreach.settings import get_settings

    tz = (await get_settings(db, user_id)).timezone
    if tz == "UTC":
        tz = (await get_budget(db, user_id)).timezone
    return (now or datetime.now(UTC)).astimezone(zone(tz))
