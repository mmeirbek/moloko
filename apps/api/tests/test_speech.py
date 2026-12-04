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
from tests.conftest import (
    AppFactory,
    add_mock_model,
    csrf_headers,
    logged_in_client,
    make_settings,
)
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

    async def local(
        settings: Settings, text: str, transport: object, voice: str | None = None
    ) -> bytes:
        return await original(settings, text, httpx2.MockTransport(handler), voice)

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


async def test_local_piper_reads_russian_in_the_roles_voice(
    app_factory: AppFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#117: with TTS_LOCAL_MODEL=piper the local service reads Russian and English, and gets
    the role's voice (it picks a female or male Piper voice by it)."""
    calls: list[dict[str, object]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/v1/audio/speech"
        calls.append(json.loads(request.content))
        return httpx2.Response(200, content=b"ID3piper")

    original = tts._local

    async def local(
        settings: Settings, text: str, transport: object, voice: str | None = None
    ) -> bytes:
        return await original(settings, text, httpx2.MockTransport(handler), voice)

    monkeypatch.setattr(tts, "_local", local)
    app = await app_factory(
        tts_url="http://tts-ru:8890",
        tts_local_model="piper",
        tts_local_voice="auto",
        chat_default_persona=True,
        chat_auto_handoff=False,
    )
    await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = await new_chat(client)
        resp = await speak(client, text="Доброе утро, вот сводка.", chat_id=chat["id"])
        assert resp.status_code == 200, resp.text
        assert resp.headers["x-voice-engine"] == "local" and resp.content == b"ID3piper"
        assert calls[-1] == {
            "model": "piper",
            "voice": "coral",  # the friend role's voice
            "input": "Доброе утро, вот сводка.",
            "response_format": "mp3",
        }
        resp = await speak(client, text="Good morning.")  # no chat: the default voice
        assert resp.headers["x-voice-engine"] == "local" and calls[-1]["voice"] == "auto"
        # Japanese is not a Piper language here: the provider reads it.
        resp = await speak(client, text="こんにちは")
        assert resp.headers["x-voice-engine"] == "provider" and len(calls) == 2


def test_local_languages_and_voice_follow_the_engine() -> None:
    kokoro = make_settings(tts_url="http://tts:8880")
    assert "ru" not in tts.local_languages(kokoro)
    assert tts.local_voice(kokoro, "coral") == "af_heart"  # Kokoro does not know "coral"
    piper = make_settings(tts_local_model="Piper", tts_local_voice="auto")
    assert tts.local_languages(piper) == ("ru", "en")
    assert tts.local_voice(piper, "onyx") == "onyx"
    assert tts.local_voice(piper, None) == "auto"
    custom = make_settings(
        tts_local_languages="ru",
        tts_local_role_voice="",  # empty in .env = automatic
    )
    assert tts.local_languages(custom) == ("ru",)
    assert custom.tts_local_role_voice is None
    forced = make_settings(tts_local_role_voice="true")
    assert tts.local_voice(forced, "coral") == "coral"
