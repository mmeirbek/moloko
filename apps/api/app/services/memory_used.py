"""«Что я использовал»: what an answer was shown from memory, resolved to how it is now.

``messages.memory_used`` keeps ids only (the source stays the truth); this reads the facts,
episodes and help rules behind them in one go, including those changed or removed since the
answer, so the panel can say "already corrected" instead of showing stale text as current.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.models.chat import Message
from app.models.episode import Episode
from app.models.help import HelpPreference
from app.models.memory import Memory
from app.models.sleep import Observation
from app.schemas.memories import (
    MemoryUsedItemsOut,
    UsedEpisodeOut,
    UsedFactOut,
    UsedObservationOut,
    UsedPreferenceOut,
)

# A corrected fact points at its replacement; a chain this long is followed to the current one.
_CHAIN = 10


def _ids(entries: Any) -> list[tuple[uuid.UUID, int | None]]:
    out: list[tuple[uuid.UUID, int | None]] = []
    for entry in entries or []:
        try:
            out.append((uuid.UUID(str(entry["id"])), entry.get("n")))
        except (KeyError, TypeError, ValueError):
            continue  # an older or damaged entry: skipped, never a reason to fail
    return out


async def _facts(
    db: AsyncSession, user_id: uuid.UUID, used: list[tuple[uuid.UUID, int | None]]
) -> list[UsedFactOut]:
    rows: dict[uuid.UUID, Memory] = {}
    wanted = {i for i, _ in used}
    for _ in range(_CHAIN):
        if not wanted:
            break
        found = (
            await db.execute(select(Memory).where(Memory.user_id == user_id, Memory.id.in_(wanted)))
        ).scalars()
        rows.update({m.id: m for m in found})
        wanted = {
            m.superseded_by
            for m in rows.values()
            if m.superseded_by is not None and m.superseded_by not in rows
        }

    def current(memory: Memory) -> Memory | None:
        seen = 0
        while memory.superseded_by is not None and seen < _CHAIN:
            nxt = rows.get(memory.superseded_by)
            if nxt is None:
                return None
            memory, seen = nxt, seen + 1
        return memory if memory.valid_to is None else None

    out: list[UsedFactOut] = []
    for memory_id, n in used:
        m = rows.get(memory_id)
        if m is None:
            out.append(UsedFactOut(n=n or 0, id=memory_id, status="gone"))
            continue
        if m.valid_to is None:
            status = "current"
        elif m.superseded_by is not None:
            status = "replaced"
        else:
            status = "closed"
        latest = current(m) if status == "replaced" else None
        out.append(
            UsedFactOut(
                n=n or 0,
                id=m.id,
                status=status,
                title=m.title,
                content=m.content,
                mention=m.mention,
                created_by=m.created_by,
                replacement=latest.content if latest is not None else None,
            )
        )
    return out


async def _episodes(
    db: AsyncSession, user_id: uuid.UUID, used: list[tuple[uuid.UUID, int | None]]
) -> list[UsedEpisodeOut]:
    rows = {
        e.id: e
        for e in (
            await db.execute(
                select(Episode).where(
                    Episode.user_id == user_id, Episode.id.in_([i for i, _ in used])
                )
            )
        ).scalars()
    }
    out: list[UsedEpisodeOut] = []
    for episode_id, n in used:
        e = rows.get(episode_id)
        if e is None or e.valid_to is not None or e.private:
            out.append(UsedEpisodeOut(n=n or 0, id=episode_id, status="gone"))
            continue
        out.append(
            UsedEpisodeOut(
                n=n or 0,
                id=e.id,
                status="closed" if e.status == "closed" else "open",
                title=e.title,
                what=e.what,
                happened_at=e.happened_at,
            )
        )
    return out


async def _prefs(
    db: AsyncSession, user_id: uuid.UUID, used: list[tuple[uuid.UUID, int | None]]
) -> list[UsedPreferenceOut]:
    rows = {
        p.id: p
        for p in (
            await db.execute(
                select(HelpPreference).where(
                    HelpPreference.user_id == user_id,
                    HelpPreference.id.in_([i for i, _ in used]),
                )
            )
        ).scalars()
    }
    out: list[UsedPreferenceOut] = []
    for pref_id, _ in used:
        p = rows.get(pref_id)
        if p is None or p.valid_to is not None or p.status not in ("active", "proposed", "off"):
            out.append(UsedPreferenceOut(id=pref_id, status="gone"))
            continue
        out.append(UsedPreferenceOut(id=p.id, status=p.status, text=p.text))
    return out


async def _observations(
    db: AsyncSession, user_id: uuid.UUID, used: list[tuple[uuid.UUID, int | None]]
) -> list[UsedObservationOut]:
    rows = {
        o.id: o
        for o in (
            await db.execute(
                select(Observation).where(
                    Observation.user_id == user_id, Observation.id.in_([i for i, _ in used])
                )
            )
        ).scalars()
    }
    out: list[UsedObservationOut] = []
    for observation_id, _ in used:
        o = rows.get(observation_id)
        if o is None or o.status not in ("accepted", "proposed", "rejected"):
            out.append(UsedObservationOut(id=observation_id, status="gone"))
            continue
        out.append(UsedObservationOut(id=o.id, status=o.status, text=o.text))
    return out


async def used_items(
    db: AsyncSession, user_id: uuid.UUID, message_id: uuid.UUID
) -> MemoryUsedItemsOut:
    message = await db.get(Message, message_id)
    if message is None or message.user_id != user_id:
        raise NotFound("Message not found.")
    used = message.memory_used or {}
    return MemoryUsedItemsOut(
        facts=await _facts(db, user_id, _ids(used.get("facts"))),
        episodes=await _episodes(db, user_id, _ids(used.get("episodes"))),
        prefs=await _prefs(db, user_id, _ids(used.get("prefs"))),
        observations=await _observations(db, user_id, _ids(used.get("observations"))),
    )
