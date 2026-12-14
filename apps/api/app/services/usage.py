"""Costs: the usage ledger, the monthly budget and the per-agent budgets.

Every model call adds a `usage_records` row (`record`). The owner sets a monthly limit
in Settings → Costs; crossing the warning share and the limit emits one
`budget.warning` event each per month (in-app + push notifications). With "stop at the
limit" on, new model calls are refused with `budget_exceeded` (`ensure_within_budget`).
Until the owner saves a budget, `DEFAULT_MONTHLY_LIMIT_USD` applies with the stop on.

An agent may also have its own monthly limit (`agents.monthly_budget_usd`). Its
subagents' calls count against it (`budget_agent_id`: the nearest persistent agent or
Orchestrator above a subagent). At `AGENT_BUDGET_WARN_PERCENT` and at 100 % the owner
gets a `budget.warning` event with `scope: "agent"`; at the limit the agent's new model
calls are always refused with `agent_budget_exceeded` (`ensure_within_agent_budget`).
Months are calendar months in UTC.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import Date, case, cast, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import DEFAULT_LIMIT_INFO
from app.core.errors import AppError
from app.events import bus
from app.models.agent import Agent
from app.models.system import SystemSetting
from app.models.usage import UsageRecord
from app.providers.base import Usage
from app.providers.gateway import ModelTarget, PaidKeysDisabled, estimate_cost, target_price
from app.providers.pricing import Price, cost_of
from app.providers.registry import is_paid
from app.services import owner_settings

BUDGET_KEY = "budget"
ALERTS_KEY = "budget_alerts"
AGENT_ALERTS_PREFIX = "agent_budget_alerts:"  # + the agent's id: alerts sent this month
MAX_PARENT_HOPS = 10  # subagents nest at most MAX_SUBAGENT_DEPTH (≤ 5) deep


OWNER_PAID_OFF = (
    "You switched paid API keys off (Settings → AI models → Background work): use Codex "
    "with your ChatGPT sign-in, a free platform or a local model."
)


class BudgetExceeded(AppError):
    status_code = 409
    code = "budget_exceeded"
    message = "The monthly budget is used up. Raise the limit in Settings → Costs."


class ModelUnpriced(AppError):
    status_code = 409
    code = "model_unpriced"
    message = (
        "This model has no known price, so the monthly limit cannot protect you. "
        'Enter its prices in Settings → Models, or turn off "stop at the limit".'
    )


class AgentBudgetExceeded(AppError):
    status_code = 409
    code = "agent_budget_exceeded"
    message = "This agent's monthly budget is used up. Raise it on the agent's page."


@dataclass(frozen=True)
class Budget:
    monthly_limit_usd: Decimal | None = None
    warn_percent: int = 80
    hard_stop: bool = False
    # The month the limit covers starts at midnight on the 1st in the owner's time zone.
    timezone: str = "UTC"
    # False: the owner never saved a budget, so the install's default applies.
    chosen: bool = True


# Costs that count against budgets: priced when the call happened, or estimated for a call
# that was cut off. ``backfill`` (priced later by reprice-usage) is history, not spending now.
COUNTED = ("live", "estimate")


def zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def month_start(now: datetime | None = None, tz: str | None = None) -> datetime:
    """Midnight on the 1st of the current month in ``tz`` (default UTC), as an aware time."""
    local = (now or datetime.now(UTC)).astimezone(zone(tz))
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def next_month(start: datetime) -> datetime:
    """Midnight on the 1st of the following month, in ``start``'s time zone."""
    if start.month == 12:
        return start.replace(year=start.year + 1, month=1)
    return start.replace(month=start.month + 1)


def month_key(now: datetime | None = None, tz: str | None = None) -> str:
    return month_start(now, tz).strftime("%Y-%m")


async def get_budget(db: AsyncSession, user_id: uuid.UUID) -> Budget:
    row = (
        await db.execute(
            select(SystemSetting).where(
                SystemSetting.user_id == user_id, SystemSetting.key == BUDGET_KEY
            )
        )
    ).scalar_one_or_none()
    if row is None:
        # A fresh install stops at a small default limit until the owner picks one (a paid key
        # with no limit is how the $140 bill happened). A saved budget is never changed.
        default = db.info.get(DEFAULT_LIMIT_INFO, Settings.model_fields[DEFAULT_LIMIT_INFO].default)
        return Budget(monthly_limit_usd=default, hard_stop=True, chosen=False)
    value = row.value or {}
    limit = value.get("monthly_limit_usd")
    return Budget(
        monthly_limit_usd=Decimal(str(limit)) if limit is not None else None,
        warn_percent=int(value.get("warn_percent", 80)),
        hard_stop=bool(value.get("hard_stop", False)),
        timezone=str(value.get("timezone") or "UTC"),
    )


async def set_budget(db: AsyncSession, user_id: uuid.UUID, budget: Budget) -> None:
    row = (
        await db.execute(
            select(SystemSetting)
            .where(SystemSetting.user_id == user_id, SystemSetting.key == BUDGET_KEY)
            .with_for_update()
        )
    ).scalar_one_or_none()
    value = {
        "monthly_limit_usd": str(budget.monthly_limit_usd)
        if budget.monthly_limit_usd is not None
        else None,
        "warn_percent": budget.warn_percent,
        "hard_stop": budget.hard_stop,
        "timezone": budget.timezone,
    }
    if row is None:
        db.add(SystemSetting(user_id=user_id, key=BUDGET_KEY, value=value))
    else:
        row.value = value


async def spent_this_month(
    db: AsyncSession, user_id: uuid.UUID, budget: Budget | None = None
) -> Decimal:
    """What counts against the limit this month (owner's time zone; live + estimate)."""
    budget = budget or await get_budget(db, user_id)
    total = (
        await db.execute(
            select(func.coalesce(func.sum(UsageRecord.cost_usd), 0)).where(
                UsageRecord.user_id == user_id,
                UsageRecord.created_at >= month_start(tz=budget.timezone),
                UsageRecord.cost_basis.in_(COUNTED),
            )
        )
    ).scalar()
    return Decimal(str(total or 0))


async def run_cost(db: AsyncSession, user_id: uuid.UUID, run_id: uuid.UUID) -> Decimal:
    """What a run cost: its ledger rows, every basis (the same rows as Settings → Costs)."""
    total = (
        await db.execute(
            select(func.coalesce(func.sum(UsageRecord.cost_usd), 0)).where(
                UsageRecord.user_id == user_id, UsageRecord.run_id == run_id
            )
        )
    ).scalar()
    return Decimal(str(total or 0))


def is_free(target: ModelTarget | None) -> bool:
    """A call that costs nothing (Codex with the ChatGPT sign-in, local models, the free
    platforms, or a price the owner set to 0): limits never stop it (owner, 2026-12-01)."""
    return target is not None and _zero(target_price(target))


def _zero(price: Price | None) -> bool:
    return price is not None and not (
        price.input or price.output or price.cache_write or price.cache_read
    )


async def model_config_is_free(
    db: AsyncSession, user_id: uuid.UUID, model_config_id: uuid.UUID | None
) -> bool:
    """The same question for a model config (or the owner's default model when None)."""
    from app.models.provider import ModelConfig, Provider
    from app.providers.pricing import load_catalog, price_for

    query = select(ModelConfig, Provider).join(Provider, Provider.id == ModelConfig.provider_id)
    if model_config_id is not None:
        query = query.where(ModelConfig.id == model_config_id)
    else:
        query = query.where(ModelConfig.user_id == user_id, ModelConfig.is_default.is_(True))
    row = (await db.execute(query.limit(1))).first()
    if row is None:
        return False
    config, provider = row
    price = price_for(
        provider_kind=provider.kind,
        model=config.model,
        base_url=provider.base_url,
        input_price_per_mtok=config.input_price_per_mtok,
        output_price_per_mtok=config.output_price_per_mtok,
        catalog=load_catalog(),
    )
    return price is not None and not (price.input or price.output)


async def lock_budget(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Serialise budget checks of one owner until the transaction ends, so a check and the
    reservation written with it are one step for parallel callers."""
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"budget:{user_id}"))))


async def ensure_within_budget(
    db: AsyncSession,
    user_id: uuid.UUID,
    target: ModelTarget | None = None,
    worst_case: Usage | None = None,
) -> None:
    """Called before a model call: refuse only when the owner asked to stop at the limit.
    With ``target``: a free model always goes through (the limit is about money); a model
    whose price is unknown is refused, because its calls would never count against the limit
    (the 2026-11 Anthropic bill that the costs page missed). A paid model is refused when the
    owner switched paid keys off. With ``worst_case`` (the most this call can be billed): also
    refused when it would take the month past the limit."""
    if (
        target is not None
        and is_paid(target.provider_kind, target.base_url, target.model)
        and await owner_settings.paid_keys_off(db, user_id)
    ):
        raise PaidKeysDisabled(OWNER_PAID_OFF)
    if target is None:
        await _ensure_spend(db, user_id, check_price=False, price=None)
    else:
        worst = estimate_cost(target, worst_case) if worst_case is not None else None
        await _ensure_spend(db, user_id, check_price=True, price=target_price(target), worst=worst)


async def ensure_price_within_budget(
    db: AsyncSession, user_id: uuid.UUID, price: Price | None
) -> None:
    """The same check for a call that is not a chat model (embeddings, speech): ``price`` is
    its list price, None when unknown."""
    await _ensure_spend(db, user_id, check_price=True, price=price)


async def _ensure_spend(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    check_price: bool,
    price: Price | None,
    worst: Decimal | None = None,
) -> None:
    if _zero(price):
        return
    budget = await get_budget(db, user_id)
    if not budget.hard_stop or budget.monthly_limit_usd is None:
        return
    if check_price and price is None:
        raise ModelUnpriced()
    limit = budget.monthly_limit_usd
    spent = await spent_this_month(db, user_id, budget)
    over = spent >= limit or (worst is not None and spent + worst > limit)
    if not over:
        return
    resets = next_month(month_start(tz=budget.timezone))
    cents = spent.quantize(Decimal("0.01"))
    renews = f"It renews on {resets:%Y-%m-%d} ({budget.timezone}); raise it in Settings → Costs."
    if spent >= limit:
        text = f"The monthly cost limit is used up: ${cents} of ${limit}. {renews}"
    else:
        assert worst is not None
        text = (
            f"This call could cost up to ${worst.quantize(Decimal('0.01'))}, more than is left "
            f"of the monthly cost limit (${cents} of ${limit} spent). {renews}"
        )
    raise BudgetExceeded(
        text,
        details={
            "spent_usd": str(cents),
            "limit_usd": str(limit),
            "resets_at": resets.isoformat(),
        },
    )


async def record_service_call(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    provider_kind: str,
    model: str,
    price: Price | None,
    source: str,
    input_units: int | None,
    output_units: int | None = 0,
) -> None:
    """Add an embedding or speech call to the ledger and check the monthly budget. Units are
    what ``price`` is per million of (tokens; characters for speech output)."""
    cost = (
        Decimal(0)
        if _zero(price)
        else cost_of(price, input_tokens=input_units, output_tokens=output_units)
    )
    db.add(
        UsageRecord(
            user_id=user_id,
            source=source,
            provider_kind=provider_kind,
            model=model,
            input_tokens=input_units or 0,
            output_tokens=output_units or 0,
            cost_usd=cost,
        )
    )
    await db.flush()
    await check_budget(db, user_id)


# --- per-agent budgets ----------------------------------------------------------------


@dataclass(frozen=True)
class AgentBudgetStatus:
    agent_id: uuid.UUID  # the budget holder (the agent, or the one above a subagent)
    name: str
    limit: Decimal | None
    spent: Decimal

    @property
    def percent(self) -> float | None:
        return float(self.spent / self.limit * 100) if self.limit else None

    @property
    def exceeded(self) -> bool:
        return self.limit is not None and self.spent >= self.limit


async def budget_holder_id(db: AsyncSession, agent_id: uuid.UUID) -> uuid.UUID:
    """Whose budget an agent's model calls count against: the agent itself, or for a
    subagent the nearest persistent agent / Orchestrator above it."""
    current = agent_id
    for _ in range(MAX_PARENT_HOPS):
        row = (
            await db.execute(
                select(Agent.agent_type, Agent.parent_agent_id).where(Agent.id == current)
            )
        ).one_or_none()
        if row is None or row[0] != "subagent" or row[1] is None:
            return current
        current = row[1]
    return current


async def agent_spent_this_month(db: AsyncSession, holder_id: uuid.UUID) -> Decimal:
    owner = (await db.execute(select(Agent.user_id).where(Agent.id == holder_id))).scalar()
    tz = (await get_budget(db, owner)).timezone if owner is not None else None
    total = (
        await db.execute(
            select(func.coalesce(func.sum(UsageRecord.cost_usd), 0)).where(
                UsageRecord.budget_agent_id == holder_id,
                UsageRecord.created_at >= month_start(tz=tz),
                UsageRecord.cost_basis.in_(COUNTED),
            )
        )
    ).scalar()
    return Decimal(str(total or 0))


async def agent_budget_status(db: AsyncSession, agent_id: uuid.UUID) -> AgentBudgetStatus:
    holder_id = await budget_holder_id(db, agent_id)
    row = (
        await db.execute(select(Agent.name, Agent.monthly_budget_usd).where(Agent.id == holder_id))
    ).one_or_none()
    name, limit = (row[0], row[1]) if row is not None else ("", None)
    return AgentBudgetStatus(
        agent_id=holder_id,
        name=name,
        limit=Decimal(str(limit)) if limit is not None else None,
        spent=await agent_spent_this_month(db, holder_id),
    )


async def ensure_within_agent_budget(
    db: AsyncSession, agent_id: uuid.UUID, target: ModelTarget | None = None
) -> None:
    """Called before an agent's model call: refuse it once the agent (or, for a subagent,
    the agent above it) has used its own monthly budget. Always a hard stop — except for a
    free model, which never costs anything."""
    if is_free(target):
        return
    status = await agent_budget_status(db, agent_id)
    if status.exceeded:
        assert status.limit is not None
        spent = status.spent.quantize(Decimal("0.01"))
        raise AgentBudgetExceeded(
            f"The monthly budget of «{status.name}» (${status.limit}) is used up: "
            f"${spent} spent. Raise it on the agent's page.",
            details={
                "agent_id": str(status.agent_id),
                "limit_usd": str(status.limit),
                "spent_usd": str(spent),
            },
        )


async def check_agent_budget(
    db: AsyncSession, user_id: uuid.UUID, holder_id: uuid.UUID, warn_percent: int
) -> None:
    """Warn the owner (one `budget.warning` per threshold, month and limit) when an
    agent's spending crosses ``warn_percent`` or 100 % of its own limit. A changed limit
    starts the alerts afresh."""
    row = (
        await db.execute(select(Agent.name, Agent.monthly_budget_usd).where(Agent.id == holder_id))
    ).one_or_none()
    if row is None or row[1] is None:
        return
    name, limit = row[0], Decimal(str(row[1]))
    spent = await agent_spent_this_month(db, holder_id)
    key = f"{AGENT_ALERTS_PREFIX}{holder_id}"
    # Parallel subagents may record at the same moment: create the row race-free, then lock it.
    await db.execute(
        pg_insert(SystemSetting)
        .values(id=uuid.uuid4(), user_id=user_id, key=key, value={})
        .on_conflict_do_nothing(index_elements=["user_id", "key"])
    )
    alerts = (
        await db.execute(
            select(SystemSetting)
            .where(SystemSetting.user_id == user_id, SystemSetting.key == key)
            .with_for_update()
        )
    ).scalar_one()
    month, limit_text = month_key(), str(limit)
    value = alerts.value or {}
    sent: list[int] = []
    if value.get("month") == month and value.get("limit_usd") == limit_text:
        sent = [int(p) for p in value.get("sent", [])]
    due = thresholds_crossed(spent, limit, warn_percent, sent)
    if not due:
        return
    alerts.value = {"month": month, "limit_usd": limit_text, "sent": sorted({*sent, *due})}
    await bus.emit(
        db,
        user_id=user_id,
        type="budget.warning",
        agent_id=holder_id,
        payload={
            "scope": "agent",
            "agent_id": str(holder_id),
            "agent_name": name,
            "month": month,
            "percent": max(due),
            "spent_usd": str(spent.quantize(Decimal("0.01"))),
            "limit_usd": limit_text,
            "hard_stop": True,
        },
    )


async def record(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    target: ModelTarget,
    usage: Usage,
    source: str,
    agent_id: uuid.UUID | None = None,
    agent_name: str | None = None,
    task_id: uuid.UUID | None = None,
    run_id: uuid.UUID | None = None,
    conversation_id: uuid.UUID | None = None,
    agent_warn_percent: int | None = None,
    basis: str = "live",
    replaces: uuid.UUID | None = None,
    alerts: bool = True,
) -> uuid.UUID:
    """Add one model call to the ledger (in the caller's transaction) and check the
    budgets: the global one, and the agent's own (``agent_warn_percent`` = its warning
    threshold, from the settings). ``replaces``: the call's reservation (its worst case,
    written before the call), now replaced by what it really cost."""
    holder_id = await budget_holder_id(db, agent_id) if agent_id is not None else None
    if replaces is not None:
        await db.execute(delete(UsageRecord).where(UsageRecord.id == replaces))
    row = UsageRecord(
        user_id=user_id,
        source=source,
        agent_id=agent_id,
        agent_name=agent_name,
        budget_agent_id=holder_id,
        task_id=task_id,
        run_id=run_id,
        conversation_id=conversation_id,
        model_config_id=target.model_config_id,
        provider_kind=target.provider_kind,
        model=target.model,
        input_tokens=usage.input_tokens or 0,
        output_tokens=usage.output_tokens or 0,
        cache_write_tokens=usage.cache_write_tokens or 0,
        cache_read_tokens=usage.cache_read_tokens or 0,
        cost_usd=estimate_cost(target, usage),
        cost_basis=basis,
    )
    db.add(row)
    await db.flush()
    if alerts:
        await check_budget(db, user_id)
        if holder_id is not None and agent_warn_percent is not None:
            await check_agent_budget(db, user_id, holder_id, agent_warn_percent)
    return row.id


def thresholds_crossed(
    spent: Decimal, limit: Decimal | None, warn_percent: int, already: list[int]
) -> list[int]:
    """Which alerts are due now (each at most once a month). Pure: tested."""
    if limit is None or limit <= 0:
        return []
    percent = spent / limit * 100
    due = [p for p in (warn_percent, 100) if percent >= p and p not in already]
    return sorted(set(due))


async def check_budget(db: AsyncSession, user_id: uuid.UUID) -> None:
    budget = await get_budget(db, user_id)
    if budget.monthly_limit_usd is None:
        return
    spent = await spent_this_month(db, user_id, budget)
    # Parallel calls may record at the same moment: create the row race-free, then lock it.
    await db.execute(
        pg_insert(SystemSetting)
        .values(id=uuid.uuid4(), user_id=user_id, key=ALERTS_KEY, value={})
        .on_conflict_do_nothing(index_elements=["user_id", "key"])
    )
    row = (
        await db.execute(
            select(SystemSetting)
            .where(SystemSetting.user_id == user_id, SystemSetting.key == ALERTS_KEY)
            .with_for_update()
        )
    ).scalar_one()
    month = month_key(tz=budget.timezone)
    sent: list[int] = []
    if (row.value or {}).get("month") == month:
        sent = [int(p) for p in row.value.get("sent", [])]
    due = thresholds_crossed(spent, budget.monthly_limit_usd, budget.warn_percent, sent)
    if not due:
        return
    row.value = {"month": month, "sent": sorted({*sent, *due})}
    percent = max(due)
    await bus.emit(
        db,
        user_id=user_id,
        type="budget.warning",
        payload={
            "month": month,
            "percent": percent,
            "spent_usd": str(spent.quantize(Decimal("0.01"))),
            "limit_usd": str(budget.monthly_limit_usd),
            "hard_stop": budget.hard_stop,
        },
    )


async def summary(db: AsyncSession, user_id: uuid.UUID, month: str | None = None) -> dict[str, Any]:
    """Totals for one month (in the owner's budget time zone): overall, per agent, per model,
    per day. ``spent_usd`` is what counts against the limit; re-priced history
    (``backfill``) and estimates are reported apart."""
    budget = await get_budget(db, user_id)
    tz = zone(budget.timezone)
    if month:
        start = datetime.strptime(month + "-01", "%Y-%m-%d").replace(tzinfo=tz)
    else:
        start = month_start(tz=budget.timezone)
    end = next_month(start)
    where = (
        UsageRecord.user_id == user_id,
        UsageRecord.created_at >= start,
        UsageRecord.created_at < end,
    )
    cost = func.coalesce(func.sum(UsageRecord.cost_usd), 0)
    counted = func.coalesce(
        func.sum(UsageRecord.cost_usd).filter(UsageRecord.cost_basis.in_(COUNTED)), 0
    )
    backfill = func.coalesce(
        func.sum(UsageRecord.cost_usd).filter(UsageRecord.cost_basis == "backfill"), 0
    )
    estimated = func.coalesce(
        func.sum(UsageRecord.cost_usd).filter(UsageRecord.cost_basis == "estimate"), 0
    )
    tokens_in = func.coalesce(func.sum(UsageRecord.input_tokens), 0)
    tokens_out = func.coalesce(func.sum(UsageRecord.output_tokens), 0)
    unpriced = func.count().filter(UsageRecord.cost_usd.is_(None))

    total = (
        await db.execute(
            select(
                counted, tokens_in, tokens_out, func.count(), unpriced, backfill, estimated
            ).where(*where)
        )
    ).one()
    # One row per budget holder (an agent together with its subagents' calls); chat
    # answers have no agent: they are grouped by source ("Chat").
    holder = func.coalesce(UsageRecord.budget_agent_id, UsageRecord.agent_id)
    no_holder_source = case((holder.is_(None), UsageRecord.source), else_=None)
    by_agent = (
        await db.execute(
            select(
                holder,
                no_holder_source,
                func.max(UsageRecord.agent_name).filter(UsageRecord.agent_id == holder),
                func.max(UsageRecord.agent_name),
                func.max(UsageRecord.source),
                cost,
                tokens_in,
                tokens_out,
                func.count(),
                func.coalesce(
                    func.sum(UsageRecord.cost_usd).filter(UsageRecord.agent_id != holder), 0
                ),
            )
            .where(*where)
            .group_by(holder, no_holder_source)
            .order_by(cost.desc(), func.count().desc())
        )
    ).all()
    holder_ids = [r[0] for r in by_agent if r[0] is not None]
    agents = {
        a.id: a
        for a in (
            await db.execute(
                select(Agent).where(Agent.user_id == user_id, Agent.id.in_(holder_ids))
            )
        ).scalars()
    }
    this_month = start == month_start(tz=budget.timezone)
    by_model = (
        await db.execute(
            select(
                UsageRecord.provider_kind,
                UsageRecord.model,
                cost,
                tokens_in,
                tokens_out,
                func.count(),
                unpriced,
            )
            .where(*where)
            .group_by(UsageRecord.provider_kind, UsageRecord.model)
            .order_by(cost.desc(), func.count().desc())
        )
    ).all()
    day = cast(func.timezone(budget.timezone, UsageRecord.created_at), Date)
    by_day = (
        await db.execute(
            select(day, cost, tokens_in + tokens_out).where(*where).group_by(day).order_by(day)
        )
    ).all()
    spent = Decimal(str(total[0]))
    limit = budget.monthly_limit_usd
    return {
        "month": start.strftime("%Y-%m"),
        "spent_usd": spent,
        "backfill_usd": Decimal(str(total[5])),
        "estimated_usd": Decimal(str(total[6])),
        "timezone": budget.timezone,
        "resets_at": end,
        "input_tokens": int(total[1]),
        "output_tokens": int(total[2]),
        "calls": int(total[3]),
        "unpriced_calls": int(total[4]),
        "budget": {
            "monthly_limit_usd": limit,
            "warn_percent": budget.warn_percent,
            "hard_stop": budget.hard_stop,
            "percent": float(spent / limit * 100) if limit else None,
            "timezone": budget.timezone,
            "chosen": budget.chosen,
        },
        "by_agent": [_agent_row(r, agents.get(r[0]), this_month) for r in by_agent],
        "by_model": [
            {
                "provider_kind": r[0],
                "model": r[1],
                "cost_usd": Decimal(str(r[2])),
                "input_tokens": int(r[3]),
                "output_tokens": int(r[4]),
                "calls": int(r[5]),
                "unpriced_calls": int(r[6]),
            }
            for r in by_model
        ],
        "by_day": [
            {"day": r[0], "cost_usd": Decimal(str(r[1])), "tokens": int(r[2])} for r in by_day
        ],
    }


async def paid_provider_enabled(db: AsyncSession, user_id: uuid.UUID, settings: Settings) -> bool:
    """Whether a provider billed per call can be used right now (the costs page warns when
    one is on and the owner never chose a limit)."""
    from app.models.provider import ModelConfig, Provider

    if not settings.allow_paid_api_keys:
        return False
    rows = (
        await db.execute(
            select(Provider.kind, Provider.base_url, ModelConfig.model)
            .outerjoin(
                ModelConfig,
                (ModelConfig.provider_id == Provider.id) & ModelConfig.enabled.is_(True),
            )
            .where(Provider.user_id == user_id, Provider.enabled.is_(True))
        )
    ).all()
    return any(is_paid(kind, base_url, model) for kind, base_url, model in rows)


def _agent_row(r: Any, agent: Agent | None, this_month: bool) -> dict[str, Any]:
    """One `by_agent` row of `summary`: the budget holder's current name and limit."""
    cost = Decimal(str(r[5]))
    limit = agent.monthly_budget_usd if agent is not None else None
    if agent is not None:
        source = "orchestrator" if agent.agent_type == "orchestrator" else "agent"
    else:
        source = r[1] or r[4]
    return {
        "agent_id": r[0],
        "name": agent.name if agent is not None else (r[2] or r[3] or source),
        "source": source,
        "cost_usd": cost,
        "input_tokens": int(r[6]),
        "output_tokens": int(r[7]),
        "calls": int(r[8]),
        "subagents_cost_usd": Decimal(str(r[9])),
        "monthly_budget_usd": limit,
        "percent": float(cost / limit * 100) if limit and this_month else None,
    }
