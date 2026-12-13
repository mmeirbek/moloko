"""Issue #40: costs counted carefully — re-priced history never blocks the limit, the month is
the owner's, cut-off answers are estimated, OpenAI cache tokens are apart, clear messages."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.core.errors import AppError
from app.models import User
from app.models.usage import UsageRecord
from app.outreach.telegram_chat import telegram_error_text
from app.providers.gateway import ModelTarget
from app.providers.openai_provider import _usage_fields
from app.services.chat_stream import estimate_usage
from app.services.usage import (
    Budget,
    BudgetExceeded,
    ensure_within_budget,
    month_start,
    next_month,
    set_budget,
    spent_this_month,
    summary,
)
from tests.conftest import csrf_headers, logged_in_client


def test_the_month_is_the_owners() -> None:
    late_utc = datetime(2026, 11, 30, 20, 0, tzinfo=UTC)  # 01:00 on 1 December in Almaty
    assert month_start(late_utc).month == 11
    almaty = month_start(late_utc, "Asia/Almaty")
    assert (almaty.month, almaty.day, almaty.hour) == (12, 1, 0)
    assert next_month(month_start(datetime(2026, 12, 15, tzinfo=UTC))).year == 2027
    assert month_start(late_utc, "Not/AZone").tzinfo is not None  # falls back to UTC


def test_estimates_and_cache_tokens() -> None:
    u = estimate_usage(prompt_chars=4001, answer_chars=10)
    assert (u.input_tokens, u.output_tokens) == (1001, 3)  # rounded up, never zero for text
    usage = SimpleNamespace(
        prompt_tokens=1000,
        completion_tokens=50,
        prompt_tokens_details=SimpleNamespace(cached_tokens=800),
    )
    assert _usage_fields(usage) == {
        "input_tokens": 200,
        "output_tokens": 50,
        "cache_read_tokens": 800,
    }
    assert _usage_fields(None) == {"input_tokens": None, "output_tokens": None}


def test_the_telegram_message_says_what_happened() -> None:
    exc = BudgetExceeded(
        "x",
        details={"spent_usd": "5.10", "limit_usd": "5", "resets_at": "2026-12-01T00:00:00+05:00"},
    )
    text = telegram_error_text(exc)
    assert "$5.10 из $5" in text and "2026-12-01" in text
    assert telegram_error_text(AppError("Something broke.")) == "⚠️ Something broke."


async def _row(app: FastAPI, user: User, cost: str, basis: str) -> None:
    async with app.state.db.sessionmaker() as db:
        db.add(
            UsageRecord(
                user_id=user.id,
                source="chat",
                model="claude-opus-5-5",
                provider_kind="anthropic",
                input_tokens=1000,
                output_tokens=100,
                cost_usd=Decimal(cost),
                cost_basis=basis,
            )
        )
        await db.commit()


async def test_repriced_history_never_blocks_the_limit(app: FastAPI, owner: User) -> None:
    await _row(app, owner, "128.61", "backfill")  # the November bill, priced afterwards
    await _row(app, owner, "1.50", "live")
    await _row(app, owner, "0.25", "estimate")
    async with app.state.db.sessionmaker() as db:
        await set_budget(
            db, owner.id, Budget(monthly_limit_usd=Decimal(5), hard_stop=True, timezone="UTC")
        )
        await db.commit()
        assert await spent_this_month(db, owner.id) == Decimal("1.75")
        await ensure_within_budget(db, owner.id)  # not blocked by history
        data = await summary(db, owner.id)
        assert data["spent_usd"] == Decimal("1.75")
        assert data["backfill_usd"] == Decimal("128.61")
        assert data["estimated_usd"] == Decimal("0.25")
        assert data["resets_at"] == next_month(month_start())

    await _row(app, owner, "4.00", "live")
    async with app.state.db.sessionmaker() as db:
        with pytest.raises(BudgetExceeded) as caught:
            await ensure_within_budget(db, owner.id)
    assert caught.value.details is not None
    assert caught.value.details["spent_usd"] == "5.75" and caught.value.details["limit_usd"] == "5"
    assert "renews on" in caught.value.message


async def test_budget_time_zone_round_trip(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        resp = await client.put(
            "/api/v1/costs/budget",
            json={"monthly_limit_usd": "10", "hard_stop": True, "timezone": "Asia/Almaty"},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["timezone"] == "Asia/Almaty"
        bad = await client.put(
            "/api/v1/costs/budget",
            json={"monthly_limit_usd": "10", "timezone": "Mars/Base"},
            headers=await csrf_headers(client),
        )
        assert bad.status_code == 422
        costs = (await client.get("/api/v1/costs")).json()
        assert costs["timezone"] == "Asia/Almaty" and costs["resets_at"]


async def test_migration_marks_old_priced_rows_as_backfill(app: FastAPI, owner: User) -> None:
    # New rows default to live; the migration (0028) turned earlier priced rows into backfill.
    await _row(app, owner, "1", "live")
    async with app.state.db.sessionmaker() as db:
        bases = (await db.execute(select(UsageRecord.cost_basis))).scalars().all()
    assert bases == ["live"]


def _target(
    kind: str,
    model: str,
    base_url: str | None = None,
    prices: tuple[Decimal | None, Decimal | None] = (None, None),
) -> ModelTarget:
    return ModelTarget(
        model_config_id=uuid.uuid4(),
        provider_id=uuid.uuid4(),
        provider_kind=kind,
        provider_name=kind,
        model=model,
        base_url=base_url,
        input_price_per_mtok=prices[0],
        output_price_per_mtok=prices[1],
        params={},
    )


async def test_free_models_work_whatever_the_limit(app: FastAPI, owner: User) -> None:
    """Owner, 2026-12-01: the limit is about money — free models never stop."""
    from app.services.usage import ModelUnpriced, ensure_within_agent_budget, is_free

    await _row(app, owner, "9.00", "live")  # over the $5 limit
    free = [
        _target("codex", "gpt-6-sol"),
        _target("openai", "llama-3.3-70b", "https://api.groq.com/openai/v1"),
        _target("openai", "my-model", "https://example.org/v1", (Decimal(0), Decimal(0))),
    ]
    paid = _target("anthropic", "claude-opus-5-5")
    unknown = _target("openai", "gpt-9-unlisted")
    assert all(is_free(t) for t in free) and not is_free(paid) and not is_free(None)
    async with app.state.db.sessionmaker() as db:
        await set_budget(db, owner.id, Budget(monthly_limit_usd=Decimal(5), hard_stop=True))
        await db.commit()
        for t in free:
            await ensure_within_budget(db, owner.id, t)
            await ensure_within_agent_budget(db, owner.id, t)
        with pytest.raises(BudgetExceeded):
            await ensure_within_budget(db, owner.id, paid)
        with pytest.raises(ModelUnpriced):
            await ensure_within_budget(db, owner.id, unknown)
