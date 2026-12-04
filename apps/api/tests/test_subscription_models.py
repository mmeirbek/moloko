"""A subscription signed in on the server counts as a connected model (issue #123): the new-chat
screen said «ИИ-модель ещё не подключена» while Claude Code was signed in, because its models
appeared only after «Подключить» in Settings. Now /models adds them itself when the owner has no
usable model — and leaves alone what the owner switched off."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import delete

from app.claude_code import client as cc_client
from app.models.provider import ModelConfig
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    csrf_headers,
    logged_in_client,
)

SIGNED_IN = {"logged_in": True, "method": "claude.ai", "version": "2.1.331", "last_check": None}
SIGNED_OUT = {"logged_in": False, "method": None, "version": "2.1.331", "last_check": None}


async def _app(
    app_factory: AppFactory,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    status: dict[str, Any],
    **overrides: Any,
) -> FastAPI:
    from app.services.users import UserService

    transport = httpx2.MockTransport(lambda _req: httpx2.Response(200, json=status))
    original = cc_client.ClaudeCodeClient.__init__

    def with_transport(self: Any, settings: Any, transport_: Any = None) -> None:
        original(self, settings, transport)

    monkeypatch.setattr(cc_client.ClaudeCodeClient, "__init__", with_transport)
    app = await app_factory(
        claude_code_url="http://claude-code.test",
        claude_code_service_token="t",
        workspace_root=str(tmp_path / "ws"),
        **overrides,
    )
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    return app


async def test_a_signed_in_claude_plan_is_a_model_without_pressing_connect(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The owner's server: paid API keys off, Claude Code signed in, nothing added in Settings.
    app = await _app(app_factory, tmp_path, monkeypatch, SIGNED_IN, allow_paid_api_keys=False)
    async with logged_in_client(app) as client:
        models = (await client.get("/api/v1/models")).json()
        assert sorted(m["model"] for m in models) == ["fable", "haiku", "opus", "sonnet"]
        assert {m["provider_kind"] for m in models} == {"claude_code"}
        assert sum(m["is_default"] for m in models) == 1
        # Once: the next listing neither adds a second provider nor more models.
        again = (await client.get("/api/v1/models")).json()
        assert len(again) == 4
        providers = (await client.get("/api/v1/providers")).json()
        assert [p["kind"] for p in providers] == ["claude_code"]


async def test_without_a_sign_in_there_is_truly_no_model(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = await _app(app_factory, tmp_path, monkeypatch, SIGNED_OUT)
    async with logged_in_client(app) as client:
        assert (await client.get("/api/v1/models")).json() == []
        assert (await client.get("/api/v1/providers")).json() == []


async def test_what_the_owner_switched_off_stays_off(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = await _app(app_factory, tmp_path, monkeypatch, SIGNED_IN)
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        models = (await client.get("/api/v1/models")).json()
        for m in models:  # every model off by hand
            resp = await client.patch(
                f"/api/v1/models/{m['id']}", json={"enabled": False}, headers=headers
            )
            assert resp.status_code == 200, resp.text
        assert (await client.get("/api/v1/models")).json() == []
        assert len((await client.get("/api/v1/models?include_disabled=true")).json()) == 4

        provider = (await client.get("/api/v1/providers")).json()[0]
        async with app.state.db.sessionmaker() as db:  # no models left, and the provider off
            await db.execute(delete(ModelConfig))
            await db.commit()
        resp = await client.patch(
            f"/api/v1/providers/{provider['id']}", json={"enabled": False}, headers=headers
        )
        assert resp.status_code == 200, resp.text
        assert (await client.get("/api/v1/models")).json() == []
        assert len((await client.get("/api/v1/providers")).json()) == 1
