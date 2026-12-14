"""The outbox (sprint 22, after T3 Code's effect outbox): notifications that leave the server —
Web Push and Telegram — are rows written in the same transaction as their event, and the
worker's relay delivers them at least once.

* A rolled-back transaction leaves no row, so nothing is announced that did not happen.
* ``(channel, dedupe_key)`` is unique: one notice (a task's completion, an approval) is one
  delivery, however many events said it (``ON CONFLICT DO NOTHING``).
* The relay leases rows (``FOR UPDATE SKIP LOCKED``), sends, then marks them. A crash between
  sending and marking sends again when the lease runs out — at least once; Web Push collapses
  the repeat by its topic and tag. Failures retry with backoff, then stop as ``failed``.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.models.event import AgentEvent, OutboxItem

logger = logging.getLogger("moloko.outbox")

# Events that may become a Web Push notice (app/push/dispatcher.py decides which do).
PUSH_TYPES = frozenset(
    {
        "approval.required",
        "task.completed",
        "task.failed",
        "budget.warning",
        "moloko.reached_out",
        "plan.approval_required",
    }
)
BATCH = 50
FIRST_RETRY_SECONDS = 5
MAX_RETRY = timedelta(minutes=15)

Outcome = Literal["sent", "skipped"]
Sender = Callable[[AsyncSession, Settings, OutboxItem, AgentEvent], Awaitable[Outcome]]


class DeliveryFailed(Exception):
    """The channel did not take it this time (network, 5xx, rate limit): try again later."""


# Rows wait in the session until its event is inserted, at commit (app/events/bus.py).
PENDING = "moloko_pending_outbox"


async def add(db: AsyncSession, event: AgentEvent, channel: str, dedupe_key: str) -> None:
    """Queue one delivery of ``event`` in the caller's transaction (a repeat is a no-op)."""
    _add(db, event, channel, dedupe_key)


def _add(db: AsyncSession, event: AgentEvent, channel: str, dedupe_key: str) -> None:
    db.info.setdefault(PENDING, []).append(
        insert(OutboxItem)
        .values(
            id=uuid.uuid4(),
            user_id=event.user_id,
            event_id=event.id,
            channel=channel,
            dedupe_key=dedupe_key[:200],
        )
        .on_conflict_do_nothing(index_elements=["channel", "dedupe_key"])
    )


def add_for(db: AsyncSession, event: AgentEvent) -> None:
    """Called by ``bus.emit`` for every stored event: queue its Web Push notice, if any."""
    if event.type not in PUSH_TYPES:
        return
    from app.push.dispatcher import notice_for  # push → services → events at import time

    notice = notice_for(event, event.created_at or datetime.now(UTC))
    if notice is not None:
        # A plan sent back and proposed again is a new question, not a repeat.
        again = f":{event.id}" if event.type == "plan.approval_required" else ""
        _add(db, event, "push", notice.key + again)


def retry_delay(attempts: int) -> timedelta:
    return min(timedelta(seconds=FIRST_RETRY_SECONDS * 2 ** max(attempts - 1, 0)), MAX_RETRY)


async def _claim(
    sessionmaker: async_sessionmaker[AsyncSession], settings: Settings
) -> list[tuple[uuid.UUID, datetime]]:
    now = datetime.now(UTC)
    until = now + timedelta(seconds=settings.outbox_lease_seconds)
    async with sessionmaker() as db:
        ids = list(
            (
                await db.execute(
                    select(OutboxItem.id)
                    .where(
                        OutboxItem.status == "pending",
                        OutboxItem.available_at <= now,
                        or_(OutboxItem.leased_until.is_(None), OutboxItem.leased_until < now),
                    )
                    .order_by(OutboxItem.created_at)
                    .limit(BATCH)
                    .with_for_update(skip_locked=True)
                )
            ).scalars()
        )
        if ids:
            await db.execute(
                update(OutboxItem)
                .where(OutboxItem.id.in_(ids))
                .values(leased_until=until, attempts=OutboxItem.attempts + 1)
            )
        await db.commit()
    return [(i, until) for i in ids]


async def _deliver_one(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    senders: dict[str, Sender],
    item_id: uuid.UUID,
    lease: datetime,
) -> bool:
    async with sessionmaker() as db:
        item = await db.get(OutboxItem, item_id)
        if item is None or item.status != "pending" or item.leased_until != lease:
            return False  # someone else's now (our lease ran out)
        event = await db.get(AgentEvent, item.event_id)
        sender = senders.get(item.channel)
        now = datetime.now(UTC)
        status, error, available = "pending", None, now
        try:
            if event is None or sender is None:
                status = "skipped"
            else:
                status = await sender(db, settings, item, event)
        except DeliveryFailed as exc:
            error = str(exc)[:300] or "delivery failed"
        except Exception as exc:
            logger.exception("outbox_sender_crashed", extra={"channel": item.channel})
            error = type(exc).__name__
        if error is not None:
            if item.attempts >= settings.outbox_max_attempts:
                status = "failed"
            available = now + retry_delay(item.attempts)
            logger.warning(
                "outbox_delivery_failed",
                extra={"channel": item.channel, "attempts": item.attempts, "error": error[:100]},
            )
        # Marked only while the lease is still ours: a relay that took over decides then.
        done = await db.execute(
            update(OutboxItem)
            .where(
                OutboxItem.id == item_id,
                OutboxItem.status == "pending",
                OutboxItem.leased_until == lease,
            )
            .values(
                status=status,
                leased_until=None,
                available_at=available,
                last_error=error,
                sent_at=now if status == "sent" else None,
            )
        )
        await db.commit()
    return status == "sent" and bool(getattr(done, "rowcount", 0))


async def relay(
    sessionmaker: async_sessionmaker[AsyncSession], settings: Settings, senders: dict[str, Sender]
) -> int:
    """One pass: deliver what is due. Returns how many were sent."""
    sent = 0
    for item_id, lease in await _claim(sessionmaker, settings):
        sent += await _deliver_one(sessionmaker, settings, senders, item_id, lease)
    return sent


async def prune(db: AsyncSession, settings: Settings, now: datetime | None = None) -> int:
    """Forget settled rows after OUTBOX_KEEP_DAYS (pending ones stay until they settle)."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=settings.outbox_keep_days)
    result = await db.execute(
        delete(OutboxItem).where(OutboxItem.status != "pending", OutboxItem.created_at < cutoff)
    )
    return int(getattr(result, "rowcount", 0) or 0)
