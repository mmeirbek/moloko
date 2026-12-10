"""Sprint 17: personal access tokens and the IDE API they open."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.models import User
from app.models.memory import Memory
from app.models.task import Task
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client, make_client


@pytest.fixture
async def app(app_factory: AppFactory) -> FastAPI:
    return await app_factory(memory_learn_enabled=True)  # IDE writes need learning on


async def new_token(client: httpx.AsyncClient, name: str = "laptop") -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/tokens", json={"name": name}, headers=await csrf_headers(client)
    )
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_tokens_open_the_ide_api_and_can_be_revoked(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        created = await new_token(client)
        token = created["token"]
        assert token.startswith("mlk_") and created["prefix"] == token[:8]
        listed = (await client.get("/api/v1/tokens")).json()
        assert "token" not in listed[0] and listed[0]["prefix"] == token[:8]

    async with make_client(app) as ide:  # no cookies, no CSRF: only the token
        assert (await ide.get("/api/v1/ide/context")).status_code == 401
        assert (await ide.get("/api/v1/ide/context", headers=bearer("mlk_nope"))).status_code == 401
        ctx = await ide.get("/api/v1/ide/context", headers=bearer(token))
        assert ctx.status_code == 200 and set(ctx.json()) == {"profile", "facts", "skills"}

        resp = await ide.post(
            "/api/v1/ide/remember",
            json={"title": "Stack", "content": "Uses FastAPI and Next.js", "project": "moloko"},
            headers=bearer(token),
        )
        assert resp.status_code == 200, resp.text
        resp = await ide.post("/api/v1/ide/ask", json={"question": "hello"}, headers=bearer(token))
        assert resp.status_code == 200 and resp.json()["answer"].startswith("Echo")
        resp = await ide.post(
            "/api/v1/ide/session",
            json={
                "transcript": "user: fix login\nassistant: fixed the CSRF check",
                "project": "moloko",
            },
            headers=bearer(token),
        )
        assert resp.status_code == 200 and resp.json()["id"]
        resp = await ide.post(
            "/api/v1/ide/tasks",
            json={"title": "Write tests for auth", "description": "pytest"},
            headers=bearer(token),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["url"].startswith("/tasks/")
        tasks = (await ide.get("/api/v1/ide/tasks", headers=bearer(token))).json()
        assert tasks[0]["title"] == "Write tests for auth"

    async with app.state.db.sessionmaker() as db:
        notes = (await db.execute(select(Memory).where(Memory.project == "moloko"))).scalars().all()
        assert {m.created_by for m in notes} == {"ide"} and len(notes) == 2
        assert (await db.execute(select(Task))).scalars().first() is not None

    async with logged_in_client(app) as client:
        revoked = await client.delete(
            f"/api/v1/tokens/{created['id']}", headers=await csrf_headers(client)
        )
        assert revoked.status_code == 204
    async with make_client(app) as ide:
        assert (await ide.get("/api/v1/ide/context", headers=bearer(token))).status_code == 401


async def test_the_session_cookie_does_not_open_the_ide_api(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        assert (await client.get("/api/v1/ide/context")).status_code == 401


async def test_ide_writes_respect_learning_and_can_be_seen_and_undone(
    app: FastAPI, owner: User
) -> None:
    """A repository the IDE model reads can try to plant facts: an IDE write needs learning
    on, leaves an audit row, is marked as coming from the IDE and can be undone."""
    from app.memory.learn import set_learning_enabled
    from app.models import AuditLog

    async with logged_in_client(app) as client:
        await add_mock_model(client)
        token = (await new_token(client))["token"]
    async with app.state.db.sessionmaker() as db:
        await set_learning_enabled(db, owner.id, False)
        await db.commit()

    async with make_client(app) as ide:
        fact = {"title": "Editor", "content": "Prefers vim"}
        resp = await ide.post("/api/v1/ide/remember", json=fact, headers=bearer(token))
        assert resp.status_code == 403 and resp.json()["error"]["code"] == "learning_off"
        resp = await ide.post(
            "/api/v1/ide/session", json={"transcript": "user: hi"}, headers=bearer(token)
        )
        assert resp.status_code == 403 and resp.json()["error"]["code"] == "learning_off"
    async with app.state.db.sessionmaker() as db:
        assert (await db.execute(select(Memory))).scalars().first() is None
        await set_learning_enabled(db, owner.id, True)
        await db.commit()

    async with make_client(app) as ide:
        resp = await ide.post("/api/v1/ide/remember", json=fact, headers=bearer(token))
        assert resp.status_code == 200, resp.text
        memory_id = resp.json()["id"]
    async with app.state.db.sessionmaker() as db:
        audits = (
            (await db.execute(select(AuditLog).where(AuditLog.resource_id == memory_id)))
            .scalars()
            .all()
        )
        assert [(a.action, a.details["source"]) for a in audits] == [("memory.created", "ide")]

    async with logged_in_client(app) as client:
        listed = (await client.get("/api/v1/memories")).json()
        assert [(m["id"], m["created_by"]) for m in listed] == [(memory_id, "ide")]
        resp = await client.post(
            f"/api/v1/memories/{memory_id}/undo", headers=await csrf_headers(client)
        )
        assert resp.status_code == 200, resp.text
        assert (await client.get("/api/v1/memories")).json() == []
