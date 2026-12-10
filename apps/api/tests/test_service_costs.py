"""Embeddings and speech through a paid provider are priced and stopped by the monthly limit;
a fresh install stops at a small default limit until the owner chooses one."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.models import User
from app.models.provider import Provider
from app.models.usage import UsageRecord
from app.providers.gateway import ModelGateway
from app.providers.mock_provider import MockProvider
from app.services import ai_services, tts
from app.services.usage import (
    Budget,
    BudgetExceeded,
    ModelUnpriced,
    ensure_within_budget,
    get_budget,
    set_budget,
)
from tests.conftest import csrf_headers, logged_in_client


class CountingMock(MockProvider):
    """The offline provider standing in for the official OpenAI API (a paid key)."""

    calls = 0

    async def embed(self, texts: list[str], model: str, dimensions: int | None = None) -> Any:
        CountingMock.calls += 1
        return [[0.1] * (dimensions or 8) for _ in texts], 1_000_000  # one million tokens


def paid_gateway(app: FastAPI) -> ModelGateway:
    CountingMock.calls = 0
    return ModelGateway(app.state.settings, provider_factory=lambda *a, **k: CountingMock())


def openai_target(embedding_model: str = "text-embedding-3-small") -> ai_services.AuxTarget:
    return ai_services.AuxTarget(
        provider_id=uuid.uuid4(),
        kind="openai",
        name="OpenAI",
        base_url=None,
        transcription_model="whisper-1",
        embedding_model=embedding_model,
        embedding_dimensions=8,
        semantic_search=True,
        api_key="sk-test",
    )


async def spend(app: FastAPI, owner: User, usd: str) -> None:
    async with app.state.db.sessionmaker() as db:
        db.add(UsageRecord(user_id=owner.id, source="chat", model="x", cost_usd=Decimal(usd)))
        await db.commit()


async def test_paid_embeddings_are_priced_and_stopped_by_the_limit(
    app: FastAPI, owner: User
) -> None:
    gateway, settings = paid_gateway(app), app.state.settings
    engine = ai_services.provider_embedder(openai_target())
    async with app.state.db.sessionmaker() as db:
        await set_budget(db, owner.id, Budget(monthly_limit_usd=Decimal(5), hard_stop=True))
        await ai_services.embed_texts(db, gateway, settings, owner.id, engine, ["a"])
        await db.commit()
        row = (await db.execute(select(UsageRecord))).scalar_one()
    assert row.source == "search" and row.cost_usd == Decimal("0.02")  # $0.02 per 1M tokens

    await spend(app, owner, "5")
    async with app.state.db.sessionmaker() as db:
        with pytest.raises(BudgetExceeded):
            await ai_services.embed_texts(db, gateway, settings, owner.id, engine, ["b"])
    assert CountingMock.calls == 1  # the second call never reached the provider


async def test_an_unpriced_paid_embedding_model_is_refused_under_the_stop(
    app: FastAPI, owner: User
) -> None:
    gateway, settings = paid_gateway(app), app.state.settings
    engine = ai_services.provider_embedder(openai_target("someone-elses-embedder"))
    async with app.state.db.sessionmaker() as db:
        await set_budget(db, owner.id, Budget(monthly_limit_usd=Decimal(5), hard_stop=True))
        with pytest.raises(ModelUnpriced):
            await ai_services.embed_texts(db, gateway, settings, owner.id, engine, ["a"])
    assert CountingMock.calls == 0


async def test_paid_speech_over_the_limit_falls_back_to_the_device_voice(
    app: FastAPI, owner: User
) -> None:
    async with app.state.db.sessionmaker() as db:
        db.add(Provider(user_id=owner.id, kind="openai", name="OpenAI", api_key_encrypted=None))
        await set_budget(db, owner.id, Budget(monthly_limit_usd=Decimal(5), hard_stop=True))
        await db.commit()
    settings = app.state.settings.model_copy(
        update={"tts_provider_model": "tts-1", "openai_api_key": None}
    )
    gateway = paid_gateway(app)
    async with app.state.db.sessionmaker() as db:
        speech = await tts.speak(db, gateway, settings, owner.id, "Hello there")
        row = (await db.execute(select(UsageRecord))).scalar_one()
    assert speech.engine == "provider"
    assert row.cost_usd == Decimal("0.000165")  # 11 characters at $15 per million

    await spend(app, owner, "5")
    async with app.state.db.sessionmaker() as db:
        with pytest.raises(tts.TtsUnavailable):
            await tts.speak(db, gateway, settings, owner.id, "Hello again")


async def test_a_fresh_install_stops_at_the_default_limit(app: FastAPI, owner: User) -> None:
    async with app.state.db.sessionmaker() as db:
        budget = await get_budget(db, owner.id)
        assert budget.monthly_limit_usd == Decimal(10) and budget.hard_stop
        assert not budget.chosen
    await spend(app, owner, "10")
    async with app.state.db.sessionmaker() as db:
        with pytest.raises(BudgetExceeded):
            await ensure_within_budget(db, owner.id)

    async with logged_in_client(app) as client:
        costs = (await client.get("/api/v1/costs")).json()
        assert costs["budget"]["chosen"] is False and costs["paid_provider"] is False
        async with app.state.db.sessionmaker() as db:
            db.add(Provider(user_id=owner.id, kind="anthropic", name="Claude"))
            await db.commit()
        assert (await client.get("/api/v1/costs")).json()["paid_provider"] is True

        # The owner's own choice (even "no stop") is kept as saved.
        resp = await client.put(
            "/api/v1/costs/budget",
            json={"monthly_limit_usd": None, "hard_stop": False},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200 and resp.json()["chosen"] is True
    async with app.state.db.sessionmaker() as db:
        budget = await get_budget(db, owner.id)
        assert budget.monthly_limit_usd is None and not budget.hard_stop and budget.chosen
        await ensure_within_budget(db, owner.id)
