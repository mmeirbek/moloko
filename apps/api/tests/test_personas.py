"""Sprint 13: roles — built-ins, the owner's own, the default for new chats, and the chat
prompt that carries the chosen role."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI

from app.models import User
from app.personas.builtin import BUILTIN_KEYS
from app.personas.service import PERSONA_HEADER
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_api import new_chat, send
from tests.test_chat_memory import make_owner


class Seen:
    def __init__(self) -> None:
        self.requests: list[ChatRequest] = []

    def __call__(self, req: ChatRequest) -> ChatResult | None:
        self.requests.append(req)
        return None  # the mock's normal echo


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> Seen:
    s = Seen()
    monkeypatch.setattr(mock_provider, "_handlers", [s])
    return s


async def personas(client: Any) -> list[dict[str, Any]]:
    resp = await client.get("/api/v1/personas")
    assert resp.status_code == 200, resp.text
    return list(resp.json())


async def test_builtins_custom_reset_and_delete(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        rows = await personas(client)
        assert [p["key"] for p in rows] == list(BUILTIN_KEYS)
        assert [p["key"] for p in rows if p["is_default"]] == ["friend"]
        assert len(await personas(client)) == len(BUILTIN_KEYS)  # created once

        resp = await client.post(
            "/api/v1/personas",
            json={"name": "Pirate", "emoji": "🏴‍☠️", "instructions": "Talk like a pirate."},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 201, resp.text
        pirate = resp.json()
        assert pirate["key"].startswith("custom-") and not pirate["builtin"]

        mentor = next(p for p in rows if p["key"] == "mentor")
        resp = await client.patch(
            f"/api/v1/personas/{mentor['id']}",
            json={"instructions": "Only short answers.", "is_default": True},
            headers=await csrf_headers(client),
        )
        assert resp.json()["is_default"] is True
        assert [p["key"] for p in await personas(client) if p["is_default"]] == ["mentor"]
        resp = await client.post(
            f"/api/v1/personas/{mentor['id']}/reset", headers=await csrf_headers(client)
        )
        assert resp.json()["instructions"] == mentor["instructions"]

        friend = rows[0]
        assert (
            await client.delete(
                f"/api/v1/personas/{friend['id']}", headers=await csrf_headers(client)
            )
        ).status_code == 409
        assert (
            await client.delete(
                f"/api/v1/personas/{pirate['id']}", headers=await csrf_headers(client)
            )
        ).status_code == 204
        empty = await client.patch(
            f"/api/v1/personas/{mentor['id']}",
            json={"name": " "},
            headers=await csrf_headers(client),
        )
        assert empty.status_code == 422


async def test_chat_uses_the_default_then_the_chosen_role(
    app_factory: AppFactory, seen: Seen
) -> None:
    app = await app_factory(chat_default_persona=True, chat_auto_handoff=False)
    await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        rows = await personas(client)
        chat = await new_chat(client)
        friend = next(p for p in rows if p["key"] == "friend")
        assert chat["persona_id"] == friend["id"]  # new chats start with the default

        events = await send(client, chat["id"], "hello there")
        assert events[-1][0] == "message.completed"
        system = seen.requests[-1].system or ""
        assert system.startswith(PERSONA_HEADER) and "### Friend" in system
        assert "Mentor" in system  # may suggest switching to the other roles

        reviewer = next(p for p in rows if p["key"] == "reviewer")
        resp = await client.patch(
            f"/api/v1/chats/{chat['id']}",
            json={"persona_id": reviewer["id"]},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200 and resp.json()["persona_id"] == reviewer["id"]
        await send(client, chat["id"], "review this diff")
        assert "### Code reviewer" in (seen.requests[-1].system or "")

        resp = await client.patch(
            f"/api/v1/chats/{chat['id']}",
            json={"persona_id": None},
            headers=await csrf_headers(client),
        )
        assert resp.json()["persona_id"] is None
        await send(client, chat["id"], "and now?")
        assert PERSONA_HEADER not in (seen.requests[-1].system or "")
