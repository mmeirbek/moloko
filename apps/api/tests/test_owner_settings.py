"""The owner's own values for .env switches (Settings → Background work)."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.provider import ModelConfig, Provider
from app.providers.gateway import PaidKeysDisabled
from app.services import owner_settings
from app.services.usage import ensure_within_budget
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_memory import make_owner

URL = "/api/v1/owner-settings"


async def test_override_wins_and_null_goes_back_to_the_server(app_factory: AppFactory) -> None:
    app = await app_factory(chat_recall_enabled=True, chess_coach_enabled=False)
    user = await make_owner(app)
    async with logged_in_client(app) as client:
        h = await csrf_headers(client)
        resp = await client.patch(
            URL,
            json={"chat_recall_enabled": False, "chess_coach_enabled": True},
            headers=h,
        )
        assert resp.status_code == 200, resp.text
        recall = resp.json()["switches"]["chat_recall_enabled"]
        assert recall == {"value": False, "server": True, "mine": True}
        async with app.state.db.sessionmaker() as db:
            mine = await owner_settings.effective(db, user.id, app.state.settings)
        assert not mine.chat_recall_enabled and mine.chess_coach_enabled

        resp = await client.patch(URL, json={"chat_recall_enabled": None}, headers=h)
        recall = resp.json()["switches"]["chat_recall_enabled"]
        assert recall == {"value": True, "server": True, "mine": False}
        assert resp.json()["switches"]["chess_coach_enabled"]["value"] is True  # untouched

        too_short = await client.patch(URL, json={"approval_ttl_minutes": 1}, headers=h)
        assert too_short.status_code == 422


async def test_paid_keys_cannot_be_switched_on_against_env(app_factory: AppFactory) -> None:
    app = await app_factory(allow_paid_api_keys=False)
    await make_owner(app)
    async with logged_in_client(app) as client:
        resp = await client.patch(
            URL, json={"allow_paid_api_keys": True}, headers=await csrf_headers(client)
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["allow_paid_api_keys"]["value"] is False  # .env is the ceiling


async def test_owner_switches_paid_keys_off(app_factory: AppFactory) -> None:
    app = await app_factory(allow_paid_api_keys=True)
    user = await make_owner(app)
    async with app.state.db.sessionmaker() as db:
        paid = Provider(user_id=user.id, kind="openai", name="OpenAI", enabled=True)
        db.add(paid)
        await db.flush()
        db.add(ModelConfig(user_id=user.id, provider_id=paid.id, model="gpt-x"))
        await db.commit()
    async with logged_in_client(app) as client:
        resp = await client.patch(
            URL, json={"allow_paid_api_keys": False}, headers=await csrf_headers(client)
        )
        assert resp.json()["allow_paid_api_keys"] == {"value": False, "server": True, "mine": True}
        assert (await client.get("/api/v1/providers/policy")).json() == {"paid_api_keys": False}
    async with app.state.db.sessionmaker() as db:
        config = (await db.execute(select(ModelConfig))).scalar_one()
        await db.refresh(config, ["provider"])
        target = app.state.gateway.target_for(config)
        with pytest.raises(PaidKeysDisabled):
            await ensure_within_budget(db, user.id, target)


async def test_background_jobs_use_the_owners_one_model(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    async with logged_in_client(app) as client:
        default = await add_mock_model(client)
        other = "mock-smart" if default["model"] != "mock-smart" else "mock-fast"
        h = await csrf_headers(client)
        unknown = await client.patch(URL, json={"background_model": "nope"}, headers=h)
        assert unknown.status_code == 422
        async with app.state.db.sessionmaker() as db:
            before = await owner_settings.background_target(
                db, app.state.gateway, app.state.settings, user.id
            )
        assert before.model == default["model"]
        resp = await client.patch(URL, json={"background_model": other}, headers=h)
        assert resp.json()["background_model"] == {"value": other, "server": "", "mine": True}
    async with app.state.db.sessionmaker() as db:
        gateway, settings = app.state.gateway, app.state.settings
        after = await owner_settings.background_target(db, gateway, settings, user.id)
        # A chat's own model is only the fallback: the chosen background model wins.
        chat = await gateway.resolve(db, user.id, None)
        summary = await owner_settings.background_target(db, gateway, settings, user.id, chat)
    assert after.model == other and summary.model == other


async def test_without_a_background_model_summaries_use_the_chats_model(
    app_factory: AppFactory,
) -> None:
    app = await app_factory()
    user = await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
    async with app.state.db.sessionmaker() as db:
        gateway, settings = app.state.gateway, app.state.settings
        config = (
            (await db.execute(select(ModelConfig).where(ModelConfig.is_default.is_(False))))
            .scalars()
            .first()
        )
        assert config is not None
        await db.refresh(config, ["provider"])
        chat = gateway.target_for(config)
        target = await owner_settings.background_target(db, gateway, settings, user.id, chat)
    assert target.model == chat.model
