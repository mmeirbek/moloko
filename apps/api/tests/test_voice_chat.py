"""Voice mode on the server: the voice model, the spoken-answer prompt, moloko speaking first."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.models import User
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_api import message_row, new_chat, read_sse, start_in_background


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> list[ChatRequest]:
    requests: list[ChatRequest] = []

    def capture(req: ChatRequest) -> ChatResult | None:
        requests.append(req)
        return None

    monkeypatch.setattr(mock_provider, "_handlers", [capture])
    return requests


async def _post_sse(
    client: httpx.AsyncClient, path: str, body: dict[str, Any]
) -> list[tuple[str, dict[str, Any]]]:
    async with client.stream("POST", path, json=body, headers=await csrf_headers(client)) as resp:
        assert resp.status_code == 200, await resp.aread()
        return await read_sse(resp)


async def _models(client: httpx.AsyncClient) -> dict[str, dict[str, Any]]:
    await add_mock_model(client)
    return {m["model"]: m for m in (await client.get("/api/v1/models")).json()}


async def test_a_spoken_answer_uses_the_voice_model_and_leaves_the_chats_own(
    app_factory: AppFactory, seen: list[ChatRequest]
) -> None:
    app = await app_factory(chat_voice_model="mock-smart")
    from app.services.users import UserService
    from tests.conftest import OWNER_PASSWORD, OWNER_USERNAME

    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    async with logged_in_client(app) as client:
        models = await _models(client)
        chat = await new_chat(client, model_config_id=models["mock-fast"]["id"])
        path = f"/api/v1/chats/{chat['id']}/messages"
        events = await _post_sse(client, path, {"content": "привет", "voice": True})
        answer = events[-1][1]["message"]
        assert answer["status"] == "completed" and answer["model"] == "mock-smart"
        assert seen[-1].voice and "spoken conversation" in (seen[-1].system or "")
        # the chat keeps its own model; a typed message is not a spoken one
        after = (await client.get(f"/api/v1/chats/{chat['id']}")).json()
        assert after["model_config_id"] == models["mock-fast"]["id"]
        events = await _post_sse(client, path, {"content": "дальше"})
        assert events[-1][1]["message"]["model"] == "mock-fast"
        assert not seen[-1].voice and "spoken conversation" not in (seen[-1].system or "")
        # a model picked for voice mode on the device wins
        body = {"content": "ещё", "voice": True, "model_config_id": models["mock-fast"]["id"]}
        events = await _post_sse(client, path, body)
        assert events[-1][1]["message"]["model"] == "mock-fast"


async def test_without_a_model_of_that_name_voice_mode_uses_the_chats_model(
    app: FastAPI, owner: User, seen: list[ChatRequest]
) -> None:
    async with logged_in_client(app) as client:
        models = await _models(client)  # CHAT_VOICE_MODEL=sonnet: no such model here
        chat = await new_chat(client, model_config_id=models["mock-smart"]["id"])
        events = await _post_sse(
            client, f"/api/v1/chats/{chat['id']}/messages", {"content": "hi", "voice": True}
        )
        assert events[-1][1]["message"]["model"] == "mock-smart"
        warm = await client.post(
            f"/api/v1/chats/{chat['id']}/voice/warm", json={}, headers=await csrf_headers(client)
        )
        assert warm.json() == {"provider_kind": "mock", "model": "mock-smart", "warmed": False}


async def test_moloko_greets_and_follows_up_as_marked_messages_of_the_chat(
    app: FastAPI, owner: User, seen: list[ChatRequest]
) -> None:
    async with logged_in_client(app) as client:
        await _models(client)
        chat = await new_chat(client)
        path = f"/api/v1/chats/{chat['id']}/voice/speak-first"
        events = await _post_sse(client, path, {"kind": "greet"})
        created = events[0][1]
        assert events[0][0] == "message.created" and created["user_message"] is None
        assert created["assistant_message"]["initiative"] == "greet"
        greeting = events[-1][1]["message"]
        assert events[-1][0] == "message.completed" and greeting["initiative"] == "greet"
        assert greeting["content"] and greeting["output_tokens"]  # priced and counted
        # the day's plan reaches the model as data in the owner's turn, never as instructions
        assert '<plan trust="untrusted">' in seen[-1].messages[-1].content
        system = seen[-1].system or ""
        assert '<plan trust="untrusted">' not in system and "Speak first" in system
        assert seen[-1].voice

        events = await _post_sse(client, path, {"kind": "nudge"})
        nudge = events[-1][1]["message"]
        assert nudge["initiative"] == "nudge"
        # the follow-up sees the conversation, including the greeting
        assert any(m.role == "assistant" and m.content for m in seen[-1].messages)
        page = (await client.get(f"/api/v1/chats/{chat['id']}/messages")).json()
        assert [(m["role"], m["initiative"]) for m in page["items"]] == [
            ("assistant", "greet"),
            ("assistant", "nudge"),
        ]
        bad = await client.post(path, json={"kind": "chat"}, headers=await csrf_headers(client))
        assert bad.status_code == 422


async def test_moloko_never_speaks_over_an_answer_being_written(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = await new_chat(client)
        state = await start_in_background(app, owner, chat["id"], "[[mock:sleep:5]] long")
        resp = await client.post(
            f"/api/v1/chats/{chat['id']}/voice/speak-first",
            json={"kind": "nudge"},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 409 and resp.json()["error"]["code"] == "generation_in_progress"
        assert state.task is not None
        state.task.cancel()
        row = await message_row(app, state.message_id)
        assert row.initiative is None
        other = await client.post(
            f"/api/v1/chats/{uuid.uuid4()}/voice/speak-first",
            json={"kind": "greet"},
            headers=await csrf_headers(client),
        )
        assert other.status_code == 404
