"""The worker renews an expiring «Войти через GitHub» sign-in (against a mocked github.com)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from app.core.crypto import secret_box
from app.integrations import github as gh
from app.models.event import AgentEvent
from app.models.tooling import Integration
from app.services.github_login import poll_due
from app.services.github_renewal import renew_due
from app.services.users import UserService
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    csrf_headers,
    logged_in_client,
)

URL = "/api/v1/integrations/github"
HOUR = timedelta(hours=1)


class FakeGitHub:
    """github.com's device flow and token renewal: each renewal spends the refresh token it
    was given and issues a new pair, like GitHub."""

    def __init__(self, *, expiring: bool = True) -> None:
        self.expiring = expiring
        self.issued = 0
        self.refresh: str | None = None
        self.valid: set[str] = set()
        self.renewals: list[dict[str, list[str]]] = []
        self.during_renewal: Callable[[], Awaitable[None]] | None = None

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def _issue(self) -> dict[str, Any]:
        self.issued += 1
        token = f"gho_access{self.issued}"
        self.valid = {token}
        answer: dict[str, Any] = {"access_token": token, "token_type": "bearer", "scope": "repo"}
        if self.expiring:
            self.refresh = f"ghr_refresh{self.issued}"
            answer |= {
                "expires_in": 28800,
                "refresh_token": self.refresh,
                "refresh_token_expires_in": 15897600,
            }
        return answer

    async def handle(self, request: httpx2.Request) -> httpx2.Response:
        url = str(request.url)
        if url == "https://github.com/login/device/code":
            return httpx2.Response(
                200,
                json={
                    "device_code": "dev",
                    "user_code": "WDJB-MJHT",
                    "verification_uri": "https://github.com/login/device",
                    "expires_in": 900,
                    "interval": 5,
                },
            )
        if url == "https://github.com/login/oauth/access_token":
            form = parse_qs(request.content.decode())
            if form["grant_type"] == ["refresh_token"]:
                self.renewals.append(form)
                if self.during_renewal is not None:
                    await self.during_renewal()
                if self.refresh is None or form["refresh_token"] != [self.refresh]:
                    return httpx2.Response(200, json={"error": "bad_refresh_token"})
            return httpx2.Response(200, json=self._issue())
        if url == "https://api.github.com/user":
            if request.headers.get("authorization", "")[7:] not in self.valid:
                return httpx2.Response(401, json={"message": "Bad credentials"})
            return httpx2.Response(200, json={"login": "octo"})
        return httpx2.Response(404, json={})


@pytest.fixture
async def app(app_factory: AppFactory) -> FastAPI:
    application = await app_factory()
    async with application.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    return application


async def sign_in(app: FastAPI, fake: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> datetime:
    """Signs in through the device flow; returns when the token was issued."""
    monkeypatch.setattr(gh, "TRANSPORT", fake.transport())
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        await client.put(f"{URL}/oauth-client", json={"client_id": "Ov23liTEST"}, headers=headers)
        assert (await client.post(f"{URL}/device", headers=headers)).status_code == 200
    at = datetime.now(UTC) + timedelta(seconds=6)
    await poll_due(app.state.db.sessionmaker, app.state.settings, now=at)
    return at


async def renew(app: FastAPI, at: datetime) -> None:
    await renew_due(app.state.db.sessionmaker, app.state.settings, now=at)


async def row(app: FastAPI) -> Integration:
    async with app.state.db.sessionmaker() as db:
        return (await db.execute(select(Integration))).scalar_one()


async def notices(app: FastAPI) -> list[str]:
    async with app.state.db.sessionmaker() as db:
        events = (
            await db.execute(select(AgentEvent).where(AgentEvent.type == "moloko.reached_out"))
        ).scalars()
        return [str(e.payload["kind"]) for e in events]


async def status(app: FastAPI) -> dict[str, Any]:
    async with logged_in_client(app) as client:
        return (await client.get(URL)).json()


async def test_an_expiring_sign_in_is_renewed_once_per_term_with_one_message(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeGitHub()
    issued = await sign_in(app, fake, monkeypatch)
    saved = await row(app)
    assert "ghr_refresh1" not in json.dumps(saved.config)  # encrypted, like the token
    assert secret_box(app.state.settings).decrypt(saved.config["refresh"]["token"]) == (
        "ghr_refresh1"
    )
    body = await status(app)
    assert body["auto_renew"] and body["status"] == "ok"
    assert datetime.fromisoformat(body["expires_at"]) == issued + 8 * HOUR

    await renew(app, issued + 6 * HOUR)  # more than an hour left: not yet
    assert fake.renewals == []

    locked_while_asking: list[bool] = []

    async def row_is_locked() -> None:  # another worker could not start a second renewal
        async with app.state.db.sessionmaker() as db:
            try:
                await db.execute(select(Integration).with_for_update(nowait=True))
            except DBAPIError:
                locked_while_asking.append(True)
            else:
                locked_while_asking.append(False)

    fake.during_renewal = row_is_locked
    due = issued + 7 * HOUR + timedelta(minutes=1)
    # two workers at once, then a retry: GitHub is asked once, the owner told once
    await asyncio.gather(renew(app, due), renew(app, due))
    await renew(app, due)
    assert len(fake.renewals) == 1 and locked_while_asking == [True]
    assert fake.renewals[0]["client_id"] == ["Ov23liTEST"]
    assert "client_secret" not in fake.renewals[0]  # device-flow tokens renew without it
    renewed = await row(app)
    box = secret_box(app.state.settings)
    assert box.decrypt(renewed.secret_encrypted or "") == "gho_access2"
    assert box.decrypt(renewed.config["refresh"]["token"]) == "ghr_refresh2"
    assert await notices(app) == ["github_renewed"]
    assert datetime.fromisoformat((await status(app))["expires_at"]) == due + 8 * HOUR

    await renew(app, due + 7 * HOUR + timedelta(minutes=1))  # the next term, new refresh token
    assert len(fake.renewals) == 2 and fake.renewals[1]["refresh_token"] == ["ghr_refresh2"]
    assert await notices(app) == ["github_renewed", "github_renewed"]


async def test_failures_only_mode_renews_silently(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app.state.settings, "github_renewal_notices", "failures")
    fake = FakeGitHub()
    issued = await sign_in(app, fake, monkeypatch)
    await renew(app, issued + 7 * HOUR + timedelta(minutes=1))
    assert len(fake.renewals) == 1 and await notices(app) == []


async def test_a_token_that_does_not_expire_is_never_renewed(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeGitHub(expiring=False)
    issued = await sign_in(app, fake, monkeypatch)
    await renew(app, issued + 400 * 24 * HOUR)
    body = await status(app)
    assert fake.renewals == [] and await notices(app) == []
    assert body["status"] == "ok" and not body["auto_renew"] and body["expires_at"] is None
    async with app.state.db.sessionmaker() as db:
        access = await gh.access_for(db, app.state.settings, (await row(app)).user_id)
    assert access is not None and access.token == "gho_access1"


async def test_a_refused_renewal_says_sign_in_again_once_and_stops(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeGitHub()
    issued = await sign_in(app, fake, monkeypatch)
    fake.refresh = None  # the owner revoked moloko on GitHub, or the refresh token expired
    due = issued + 7 * HOUR + timedelta(minutes=1)
    await renew(app, due)
    await renew(app, due + timedelta(minutes=1))
    body = await status(app)
    assert body["status"] == "error" and "Sign in again" in body["last_error"]
    assert not body["auto_renew"]
    assert len(fake.renewals) == 1 and await notices(app) == ["github_failed"]

    await sign_in(app, fake, monkeypatch)  # signing in again starts renewing afresh
    body = await status(app)
    assert body["status"] == "ok" and body["auto_renew"]


async def test_signing_out_stops_renewal(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeGitHub()
    issued = await sign_in(app, fake, monkeypatch)
    async with logged_in_client(app) as client:  # «Выйти»
        await client.put(URL, json={"clear_token": True}, headers=await csrf_headers(client))
    await renew(app, issued + 7 * HOUR + timedelta(minutes=1))
    assert fake.renewals == [] and await notices(app) == []
    assert (await row(app)).config["refresh"] is None
