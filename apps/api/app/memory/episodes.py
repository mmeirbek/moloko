"""Episodes (Memory v3): what happened in the owner's life, when, what they felt and how it
ended. Reflection (``memory/learn.py``) proposes them in the same model call as facts; this
module chooses which ones are current and writes the proposed changes.

"Current" = not withdrawn (``valid_to``), not private, and either still open or from the last
``RECENT_DAYS`` days. Those are what reflection sees (numbered) and what the chat prompt shows
(``memory/context.py``)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.episode import Episode

RECENT_DAYS = 7  # the design's "open plus the last week"
LONG_FIELDS = ("what", "feeling", "outcome")  # cut to MEMORY_ENTRY_MAX_CHARS


@dataclass(frozen=True)
class EpisodeOp:
    """A change reflection proposed. ``fields`` holds only valid, changed values."""

    op: str  # add | update
    episode: int | None = None  # update: its number in the list the model saw
    fields: dict[str, Any] = field(default_factory=dict)


async def current_episodes(
    db: AsyncSession, user_id: uuid.UUID, today: date, limit: int
) -> list[Episode]:
    """Open episodes and those of the last RECENT_DAYS days: open first, newest first."""
    since = today - timedelta(days=RECENT_DAYS)
    rows = await db.execute(
        select(Episode)
        .where(
            Episode.user_id == user_id,
            Episode.valid_to.is_(None),
            Episode.private.is_(False),
            or_(
                Episode.status == "open",
                func.coalesce(Episode.happened_until, Episode.happened_at) >= since,
            ),
        )
        .order_by(
            (Episode.status == "open").desc(),
            Episode.happened_at.desc(),
            Episode.created_at.desc(),
            Episode.id,
        )
        .limit(limit)
    )
    return list(rows.scalars())


def date_span(episode: Episode) -> str:
    start = episode.happened_at.isoformat()
    if episode.happened_until and episode.happened_until != episode.happened_at:
        return f"{start}..{episode.happened_until.isoformat()}"
    return start


@dataclass
class EpisodeResult:
    added: list[uuid.UUID] = field(default_factory=list)
    updated: list[uuid.UUID] = field(default_factory=list)


async def apply_episode_ops(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    known: list[uuid.UUID],
    ops: list[EpisodeOp],
    conversation_id: uuid.UUID | None,
    source_message_id: uuid.UUID | None,
    max_chars: int,
    now: datetime | None = None,
) -> EpisodeResult:
    """Write the changes in the caller's transaction. ``known`` = the ids behind the numbers
    the model saw; an episode deleted or withdrawn meanwhile is left alone."""
    now = now or datetime.now(UTC)
    result = EpisodeResult()
    for op in ops:
        values = {
            k: (v[:max_chars] if isinstance(v, str) and k in LONG_FIELDS else v)
            for k, v in op.fields.items()
        }
        if op.op == "add":
            episode = Episode(
                user_id=user_id,
                conversation_id=conversation_id,
                source_message_id=source_message_id,
                created_by="learned",
                **values,
            )
            db.add(episode)
            await db.flush()
            result.added.append(episode.id)
            continue
        if op.episode is None or not 1 <= op.episode <= len(known):
            continue
        row = (
            await db.execute(
                select(Episode)
                .where(Episode.id == known[op.episode - 1], Episode.user_id == user_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if row is None or row.valid_to is not None:
            continue
        for key, value in values.items():
            setattr(row, key, value)
        if row.valence is not None and not row.feeling:
            row.valence = None
        if row.happened_until is not None and row.happened_until < row.happened_at:
            row.happened_until = None
        row.updated_at = now
        result.updated.append(row.id)
    await db.flush()
    return result
