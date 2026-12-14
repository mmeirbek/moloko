"""The nightly memory tidy-up (memory v3; Letta's sleep-time agents, our own code).

Every 30 minutes the worker (``sleep_due``) takes owners who have been quiet for
``MEMORY_SLEEP_IDLE_MINUTES`` and were last tidied more than ``MEMORY_SLEEP_HOURS`` ago, and
runs the steps of ``memory/sleep_steps.py``, then keeps the profile short (step 4: the profile
rewrite asked for at most PROFILE_SHARE of ``PROFILE_BLOCK_MAX_CHARS``; locked blocks and
``help_style`` are never written).

Rules:

* Learning off (server or owner) = no tidy-up: it is the same consent.
* Money: every call is priced and goes to the ledger as ``memory``; the monthly limit stops
  it; and a run never makes more than ``MEMORY_SLEEP_MAX_CALLS`` calls or spends more than
  ``MEMORY_SLEEP_MAX_USD`` (checked against the worst case of the next call before making it).
  A model with no known price is not used. Hitting a cap stops the run cleanly (``stopped``).
* The run's row is written before the first call and always finished: an error is stored as
  an error, never as an empty success. A row left unfinished by a stopped worker is marked
  ``interrupted`` by the next claim.
* Nothing is deleted, locked blocks and pinned facts are never changed, and nothing the model
  inferred becomes a fact. Every change is in the run's journal and can be undone
  (``services/memory_sleep.py``).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.events import bus
from app.memory.learn import learn_target, learning_enabled, model_by_name
from app.memory.sleep_steps import close_stale, find_patterns, item, journal, merge_duplicates
from app.models.chat import Message
from app.models.sleep import MemorySleepRun
from app.models.user import User
from app.providers.base import ChatMessage, ChatRequest, Usage
from app.providers.gateway import ModelGateway, ModelTarget, estimate_cost, target_price
from app.providers.pricing import cost_of
from app.services import owner_settings

logger = logging.getLogger("moloko.memory.sleep")

PROFILE_SHARE = 0.7
LOCK_CLASS = 0x51EE9  # pg advisory lock namespace of this job
RUN_GONE_AFTER = timedelta(hours=1)  # an unfinished run older than this was interrupted
CHARS_PER_TOKEN = 2  # a pessimistic guess for the worst case of the next call


class Stop(Exception):
    """A cap was reached: the run ends here, keeping what it did."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class Allowance:
    """The per-run caps. ``before`` refuses a call that could go over them; ``after`` counts
    what a call cost. ``ask`` does both around one call and writes it to the ledger."""

    sessionmaker: async_sessionmaker[AsyncSession]
    gateway: ModelGateway
    settings: Settings
    user_id: uuid.UUID
    target: ModelTarget
    calls: int = 0
    cost: Decimal = field(default_factory=Decimal)

    async def before(self, target: ModelTarget, request: ChatRequest) -> None:
        from app.services.usage import BudgetExceeded, ModelUnpriced, ensure_within_budget

        if self.calls >= self.settings.memory_sleep_max_calls:
            raise Stop("max_calls")
        price = target_price(target)
        if price is None:
            raise Stop("model_unpriced")
        size = len(request.system or "") + sum(len(m.content) for m in request.messages)
        worst = cost_of(
            price,
            input_tokens=size // CHARS_PER_TOKEN + 1,
            output_tokens=request.max_tokens or 4096,
        ) or Decimal(0)
        if self.cost + worst > Decimal(str(self.settings.memory_sleep_max_usd)):
            raise Stop("max_usd")
        async with self.sessionmaker() as db:
            try:
                await ensure_within_budget(db, self.user_id, target)
            except (BudgetExceeded, ModelUnpriced) as exc:
                raise Stop("budget") from exc

    def after(self, target: ModelTarget, usage: Usage) -> None:
        self.calls += 1
        self.cost += estimate_cost(target, usage) or Decimal(0)

    async def ask(self, system: str, text: str, max_tokens: int) -> str:
        from app.services import usage as ledger

        request = ChatRequest(
            model=self.target.model,
            system=system,
            messages=(ChatMessage(role="user", content=text),),
            max_tokens=max_tokens,
        )
        await self.before(self.target, request)
        response = await self.gateway.complete(self.target, request)
        self.after(self.target, response.usage)
        async with self.sessionmaker() as db:
            await ledger.record(
                db, user_id=self.user_id, target=self.target, usage=response.usage, source="memory"
            )
            await bus.commit(db)
        return response.text or ""


def _lock_key(user_id: uuid.UUID) -> int:
    return int.from_bytes(user_id.bytes[:4], "big", signed=True)


async def last_run_at(db: AsyncSession, user_id: uuid.UUID) -> datetime | None:
    return (
        await db.execute(
            select(func.max(MemorySleepRun.started_at)).where(MemorySleepRun.user_id == user_id)
        )
    ).scalar()


async def is_due(db: AsyncSession, user_id: uuid.UUID, settings: Settings, now: datetime) -> bool:
    """Learning on, the owner quiet for MEMORY_SLEEP_IDLE_MINUTES, the last run more than
    MEMORY_SLEEP_HOURS ago."""
    if not await learning_enabled(db, user_id, settings):
        return False
    spoke = (
        await db.execute(
            select(func.max(Message.created_at)).where(
                Message.user_id == user_id, Message.role == "user"
            )
        )
    ).scalar()
    if spoke is not None and now - spoke < timedelta(minutes=settings.memory_sleep_idle_minutes):
        return False
    last = await last_run_at(db, user_id)
    return last is None or now - last >= timedelta(hours=settings.memory_sleep_hours)


async def claim(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    user_id: uuid.UUID,
    now: datetime,
) -> uuid.UUID | None:
    """Start a run, or None when another worker holds this owner or a run is recent. The
    advisory lock makes the check and the insert one step across workers."""
    async with sessionmaker() as db:
        locked = (
            await db.execute(
                text("SELECT pg_try_advisory_xact_lock(:a, :b)"),
                {"a": LOCK_CLASS, "b": _lock_key(user_id)},
            )
        ).scalar()
        if not locked:
            return None
        await db.execute(
            update(MemorySleepRun)
            .where(
                MemorySleepRun.user_id == user_id,
                MemorySleepRun.finished_at.is_(None),
                MemorySleepRun.started_at < now - RUN_GONE_AFTER,
            )
            .values(finished_at=now, error="interrupted")
        )
        last = await last_run_at(db, user_id)
        if last is not None and now - last < timedelta(hours=settings.memory_sleep_hours):
            await db.commit()
            return None
        run = MemorySleepRun(user_id=user_id, started_at=now)
        db.add(run)
        await db.flush()
        run_id = run.id
        await db.commit()
    return run_id


async def sleep_target(
    db: AsyncSession, gateway: ModelGateway, settings: Settings, user_id: uuid.UUID
) -> ModelTarget:
    """MEMORY_SLEEP_MODEL → MEMORY_LEARN_MODEL → CHAT_SUMMARY_MODEL → the default model."""
    settings = await owner_settings.effective(db, user_id, settings)
    name = settings.memory_sleep_model.strip()
    if name:
        found = await model_by_name(db, gateway, user_id, name)
        if found is not None:
            return found
    default = await gateway.resolve(db, user_id, None)
    return await learn_target(db, gateway, settings, user_id, default)


async def keep_profile_short(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    run_id: uuid.UUID,
    allowance: Allowance,
    now: datetime,
) -> None:
    """Step 4: when an unlocked block (not ``help_style``) is longer than PROFILE_SHARE of
    the limit, rewrite the profile asking for that length. Locked blocks are never written."""
    from app.memory.profile import consolidate, ensure_blocks

    short = int(settings.profile_block_max_chars * PROFILE_SHARE)
    async with sessionmaker() as db:
        if not (await owner_settings.effective(db, user_id, settings)).profile_enabled:
            return
        blocks = await ensure_blocks(db, user_id)
        before = {k: b.revision for k, b in blocks.items()}
        await db.commit()
    long = [
        k
        for k, b in blocks.items()
        if k != "help_style" and not b.locked and len(b.content) > short
    ]
    if not long:
        return
    changed = await consolidate(
        sessionmaker,
        gateway,
        settings,
        user_id,
        now=now,
        max_chars=short,
        target=allowance.target,
        guard=allowance,
    )
    if changed:
        async with sessionmaker() as db:
            entry = item("profile", "done", blocks={k: before[k] for k in changed})
            await journal(db, run_id, [entry])
            await db.commit()


async def run_sleep(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    *,
    now: datetime | None = None,
) -> uuid.UUID | None:
    """One tidy-up for one owner (the caller checked it is due). Returns the run's id, or None
    when it could not be claimed."""
    from app.memory.prompt import owner_now
    from app.services.audit import AuditService

    now = now or datetime.now(UTC)
    run_id = await claim(sessionmaker, settings, user_id, now)
    if run_id is None:
        return None
    stopped: str | None = None
    error: str | None = None
    allowance: Allowance | None = None
    try:
        async with sessionmaker() as db:
            target = await sleep_target(db, gateway, settings, user_id)
            today = (await owner_now(db, user_id, now)).date()
        allowance = Allowance(sessionmaker, gateway, settings, user_id, target)
        await merge_duplicates(sessionmaker, settings, user_id, run_id, allowance.ask, now)
        await close_stale(sessionmaker, settings, user_id, run_id, allowance.ask, now, today)
        await find_patterns(sessionmaker, settings, user_id, run_id, allowance.ask, now, today)
        await keep_profile_short(sessionmaker, gateway, settings, user_id, run_id, allowance, now)
    except Stop as exc:
        stopped = exc.reason
    except AppError as exc:  # no model, a provider error: stored as such
        error = exc.code[:64]
    except Exception as exc:  # noqa: BLE001 — the run row must still be finished
        error = type(exc).__name__[:64]
        logger.warning("memory_sleep_failed", extra={"error": error})
    async with sessionmaker() as db:
        run = (
            await db.execute(
                select(MemorySleepRun).where(MemorySleepRun.id == run_id).with_for_update()
            )
        ).scalar_one()
        run.finished_at = datetime.now(UTC)
        run.stopped = stopped
        run.error = error
        if allowance is not None:
            run.calls = allowance.calls
            run.cost_usd = allowance.cost
        await AuditService(db).record(
            "memory.sleep",
            "failure" if error else "success",
            actor_type="system",
            user_id=user_id,
            resource_type="memory_sleep_run",
            resource_id=str(run_id),
            details={  # counts only: memory can hold personal details
                "merged": run.merged,
                "closed": run.closed,
                "proposed": run.proposed,
                "calls": run.calls,
                "stopped": stopped,
                "error": error,
            },
        )
        await db.commit()
    return run_id


async def sleep_due(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: ModelGateway,
    settings: Settings,
    now: datetime | None = None,
) -> int:
    """Every 30 minutes (worker): tidy up every owner who is due. Returns how many ran."""
    if not settings.memory_sleep_enabled:
        return 0
    now = now or datetime.now(UTC)
    async with sessionmaker() as db:
        users = list((await db.execute(select(User.id))).scalars())
        due = [u for u in users if await is_due(db, u, settings, now)]
    done = 0
    for user_id in due:
        if await run_sleep(sessionmaker, gateway, settings, user_id, now=now) is not None:
            done += 1
    return done
