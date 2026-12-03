"""Sprint 15: reading answers aloud — local Kokoro first (its languages), then the provider
with the role's voice, else 409 so the app uses the device's voice."""

from __future__ import annotations

import json

import httpx
import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.core.config import Settings
from app.models import User
from app.models.chat import Message
from app.models.usage import UsageRecord
from app.services import tts
from app.services.tts import language_of, speakable
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_api import new_chat, send
from tests.test_chat_memory import make_owner


def test_speakable_and_language() -> None:
    text = "# Title\n\nUse **this**:\n```py\nprint(1)\n```\nSee [docs](https://x.y) and `cfg`."
    assert speakable(text, 1000) == "Title Use this: See docs and cfg."
    assert speakable("a" * 50, 10) == "a" * 10
    assert language_of("Привет, как дела?") == "ru"
    assert language_of("こんにちは") == "ja"
    assert language_of("你好") == "zh"
    assert language_of("Hello there") == "en"


async def speak(client: httpx.AsyncClient, **body: object) -> httpx.Response:
    return await client.post("/api/v1/voice/speak", json=body, headers=await csrf_headers(client))


async def test_provider_reads_a_chat_answer_with_the_roles_voice(
    app_factory: AppFactory,
) -> None:
    app = await app_factory(chat_default_persona=True, chat_auto_handoff=False)
    await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)  # the mock provider also speaks
        chat = await new_chat(client)
        await send(client, chat["id"], "Как дела?")
        async with app.state.db.sessionmaker() as db:
            answer = (
                await db.execute(select(Message).where(Message.role == "assistant"))
            ).scalar_one()
        resp = await speak(client, message_id=str(answer.id))
        assert resp.status_code == 200, resp.text
        assert resp.headers["content-type"] == "audio/mpeg"
        assert resp.headers["x-voice-engine"] == "provider"
        assert resp.headers["x-voice-language"] == "ru"
        assert resp.content.startswith(b"ID3mock:coral:")  # the friend role's voice
        assert (await speak(client)).status_code == 422
        assert (await speak(client, text="```only code```")).status_code == 422
    async with app.state.db.sessionmaker() as db:
        sources = (await db.execute(select(UsageRecord.source))).scalars().all()
    assert "voice" in sources


async def test_without_any_speech_service_the_app_falls_back(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:  # no provider at all
        resp = await speak(client, text="Hello")
        assert resp.status_code == 409 and resp.json()["error"]["code"] == "tts_unavailable"


async def test_local_kokoro_first_for_its_languages(
    app_factory: AppFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, object]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(request.content))
        return httpx2.Response(200, content=b"ID3kokoro")

    original = tts._local

    async def local(settings: Settings, text: str, transport: object) -> bytes:
        return await original(settings, text, httpx2.MockTransport(handler))

    monkeypatch.setattr(tts, "_local", local)
    app = await app_factory(tts_url="http://tts:8880")
    await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        resp = await speak(client, text="Good morning, here is your digest.")
        assert resp.headers["x-voice-engine"] == "local" and resp.content == b"ID3kokoro"
        assert calls[-1]["voice"] == "af_heart" and calls[-1]["model"] == "kokoro"
        # Russian is not a Kokoro language: the provider reads it.
        resp = await speak(client, text="Доброе утро")
        assert resp.headers["x-voice-engine"] == "provider" and len(calls) == 1


async def test_voice_mode_reads_a_sentence_in_the_chats_role_voice(
    app_factory: AppFactory,
) -> None:
    """Sprint 21: voice mode speaks the answer sentence by sentence as plain text; the chat id
    keeps the role's voice. Someone else's (or no) chat is not found."""
    app = await app_factory(chat_default_persona=True, chat_auto_handoff=False)
    await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = await new_chat(client)
        resp = await speak(client, text="Первое предложение.", chat_id=chat["id"])
        assert resp.status_code == 200, resp.text
        assert resp.content.startswith(b"ID3mock:coral:")  # the friend role's voice
        missing = await speak(client, text="Hi.", chat_id="00000000-0000-0000-0000-000000000000")
        assert missing.status_code == 404
