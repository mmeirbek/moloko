"""«Войти через GitHub»: the OAuth device flow against a mocked github.com."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.integrations import github as gh
from app.models.tooling import Integration
from app.services.github_login import poll_due
from app.services.users import UserService
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    csrf_headers,
    logged_in_client,
)

CLIENT_ID = "Ov23liTESTCLIENT0001"
TOKEN = "gho_" + "t" * 36
URL = "/api/v1/integrations/github"
MakeApp = Callable[..., Awaitable[FastAPI]]


class FakeGitHub:
    """github.com's device endpoints and api.github.com/user; token answers are scripted."""

    def __init__(self, answers: list[dict[str, object]], device_status: int = 200) -> None:
        self.answers = answers
        self.device_status = device_status
        self.log: list[httpx2.Request] = []

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.log.append(request)
        url = str(request.url)
        if url == "https://github.com/login/device/code":
            if self.device_status != 200:
                return httpx2.Response(self.device_status, json={"error": "Not Found"})
            return httpx2.Response(
                200,
                json={
                    "device_code": "dev-code-secret",
                    "user_code": "WDJB-MJHT",
                    "verification_uri": "https://evil.example/login/device",
                    "expires_in": 900,
                    "interval": 5,
                },
            )
        if url == "https://github.com/login/oauth/access_token":
            return httpx2.Response(200, json=self.answers.pop(0))
        if url == "https://api.github.com/user":
            if request.headers.get("authorization") != f"Bearer {TOKEN}":
                return httpx2.Response(401, json={"message": "Bad credentials"})
            return httpx2.Response(
                200,
                json={
                    "login": "octo",
                    "avatar_url": "https://avatars.githubusercontent.com/u/1?v=4",
                },
            )
        return httpx2.Response(404, json={})

    def token_polls(self) -> list[httpx2.Request]:
        return [r for r in self.log if r.url.path == "/login/oauth/access_token"]


@pytest.fixture
async def make_app(app_factory: AppFactory) -> MakeApp:
    async def factory(**overrides: Any) -> FastAPI:
        app = await app_factory(**overrides)
        async with app.state.db.sessionmaker() as db:
            await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
        return app

    return factory


async def start(app: FastAPI, fake: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr(gh, "TRANSPORT", fake.transport())
    async with logged_in_client(app) as client:
        saved = await client.put(
            f"{URL}/oauth-client", json={"client_id": CLIENT_ID}, headers=await csrf_headers(client)
        )
        assert saved.status_code == 200, saved.text
        resp = await client.post(f"{URL}/device", headers=await csrf_headers(client))
        assert resp.status_code == 200, resp.text
        return resp.json()


async def tick(app: FastAPI, at: datetime) -> None:
    await poll_due(app.state.db.sessionmaker, app.state.settings, now=at)


async def started_at(app: FastAPI) -> datetime:
    """When the server started the sign-in (its first poll is one interval later)."""
    async with app.state.db.sessionmaker() as db:
        device = (await db.execute(select(Integration))).scalar_one().config["device"]
    return datetime.fromisoformat(device["next_poll_at"]) - timedelta(seconds=device["interval"])


async def state(app: FastAPI) -> dict[str, Any]:
    async with logged_in_client(app) as client:
        return (await client.get(URL)).json()


async def test_sign_in_waits_slows_down_and_stores_the_token_encrypted(
    make_app: MakeApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = await make_app()
    fake = FakeGitHub(
        [
            {"error": "authorization_pending"},
            {"error": "slow_down", "interval": 10},
            {"access_token": TOKEN, "token_type": "bearer", "scope": "repo,workflow"},
        ]
    )
    body = await start(app, fake, monkeypatch)
    began = await started_at(
        app
    )  # the server's clock, not the test's: a slow start must not shift it
    device = body["device"]
    assert device["status"] == "pending" and device["user_code"] == "WDJB-MJHT"
    # the link is always GitHub's own page, whatever the answer said
    assert device["verification_uri"] == "https://github.com/login/device"
    assert "dev-code-secret" not in json.dumps(body)
    sent = parse_qs(fake.log[0].content.decode())
    assert sent == {"client_id": [CLIENT_ID], "scope": ["repo workflow"]}
    assert fake.log[0].headers["accept"] == "application/json"

    await tick(app, began + timedelta(seconds=1))  # before the interval: GitHub is not asked
    assert fake.token_polls() == []
    await tick(app, began + timedelta(seconds=6))  # authorization_pending
    await tick(app, began + timedelta(seconds=12))  # slow_down → wait 10 s from now
    await tick(app, began + timedelta(seconds=20))  # too early after slow_down
    assert len(fake.token_polls()) == 2
    poll = parse_qs(fake.token_polls()[0].content.decode())
    assert poll["device_code"] == ["dev-code-secret"]
    assert poll["grant_type"] == ["urn:ietf:params:oauth:grant-type:device_code"]

    await tick(app, began + timedelta(seconds=23))  # success
    body = await state(app)
    assert body["connected"] and body["auth_method"] == "oauth" and body["login"] == "octo"
    assert body["avatar_url"] == "https://avatars.githubusercontent.com/u/1?v=4"
    assert body["device"] is None and TOKEN not in json.dumps(body)
    async with app.state.db.sessionmaker() as db:
        row = (await db.execute(select(Integration))).scalar_one()
    assert row.secret_encrypted and TOKEN not in row.secret_encrypted
    assert "dev-code-secret" not in json.dumps(row.config)

    async with logged_in_client(app) as client:  # «Выйти»
        out = await client.put(URL, json={"clear_token": True}, headers=await csrf_headers(client))
    assert not out.json()["connected"] and out.json()["auth_method"] is None


@pytest.mark.parametrize(
    ("answer", "status"),
    [
        ({"error": "access_denied"}, "denied"),
        ({"error": "expired_token"}, "expired"),
        ({"error": "device_flow_disabled"}, "error"),
    ],
)
async def test_sign_in_that_github_refuses_ends_without_a_token(
    make_app: MakeApp,
    monkeypatch: pytest.MonkeyPatch,
    answer: dict[str, object],
    status: str,
) -> None:
    app = await make_app()
    fake = FakeGitHub([answer])
    await start(app, fake, monkeypatch)
    await tick(app, datetime.now(UTC) + timedelta(seconds=6))
    await tick(app, datetime.now(UTC) + timedelta(seconds=60))  # stopped: no more polls
    body = await state(app)
    assert body["device"]["status"] == status and not body["connected"]
    assert len(fake.token_polls()) == 1
    if status == "error":
        assert "Device Flow" in body["device"]["error"]


async def test_sign_in_past_its_deadline_expires_without_asking_github(
    make_app: MakeApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = await make_app()
    fake = FakeGitHub([])
    await start(app, fake, monkeypatch)
    await tick(app, datetime.now(UTC) + timedelta(seconds=901))
    assert (await state(app))["device"]["status"] == "expired" and fake.token_polls() == []


async def test_a_cancelled_sign_in_is_not_polled(
    make_app: MakeApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = await make_app()
    fake = FakeGitHub([{"access_token": TOKEN, "scope": "repo"}])
    await start(app, fake, monkeypatch)
    async with logged_in_client(app) as client:
        out = await client.delete(f"{URL}/device", headers=await csrf_headers(client))
    assert out.json()["device"] is None
    await tick(app, datetime.now(UTC) + timedelta(seconds=6))
    assert fake.token_polls() == [] and not (await state(app))["connected"]


async def test_client_id_is_needed_and_the_environment_wins(
    make_app: MakeApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = await make_app()
    monkeypatch.setattr(gh, "TRANSPORT", FakeGitHub([], device_status=404).transport())
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        early = await client.post(f"{URL}/device", headers=headers)
        assert early.status_code == 409
        assert early.json()["error"]["code"] == "github_oauth_not_configured"
        bad = await client.put(f"{URL}/oauth-client", json={"client_id": "x y"}, headers=headers)
        assert bad.status_code == 422
        await client.put(f"{URL}/oauth-client", json={"client_id": CLIENT_ID}, headers=headers)
        unknown = await client.post(f"{URL}/device", headers=headers)  # GitHub: 404
        assert unknown.status_code == 502 and "Client ID" in unknown.json()["error"]["message"]

    monkeypatch.setattr(app.state.settings, "github_oauth_client_id", "Ov23liFROMTHEENV0001")
    body = await state(app)
    assert body["oauth_client_id"] == "Ov23liFROMTHEENV0001"
    assert body["oauth_client_id_source"] == "env"


async def test_saving_with_a_token_github_rejects_keeps_the_sign_in(
    make_app: MakeApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The browser autofilled the owner's password into «Новый токен» and the owner pressed
    «Сохранить»: the sign-in must survive, and the owner must see why nothing was saved."""
    app = await make_app()
    fake = FakeGitHub([{"access_token": TOKEN, "token_type": "bearer", "scope": "repo,workflow"}])
    await start(app, fake, monkeypatch)
    await tick(app, datetime.now(UTC) + timedelta(seconds=6))
    async with app.state.db.sessionmaker() as db:
        before = (await db.execute(select(Integration))).scalar_one().secret_encrypted

    async with logged_in_client(app) as client:
        resp = await client.put(
            URL,
            json={"token": "hunter2-correct-horse-battery", "allowed_repos": ["octo/app"]},
            headers=await csrf_headers(client),
        )
    assert resp.status_code == 422, resp.text
    assert "hunter2" not in resp.text
    body = await state(app)
    assert body["connected"] and body["auth_method"] == "oauth" and body["status"] == "ok"
    assert body["allowed_repos"] == []  # nothing from the refused save was applied
    async with app.state.db.sessionmaker() as db:
        assert (await db.execute(select(Integration))).scalar_one().secret_encrypted == before
