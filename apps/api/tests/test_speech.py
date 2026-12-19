"""Speech synthesis for the video studio's synthesized voice-over: the local service first
(its languages), then the owner's provider, else ``TtsUnavailable`` (the render says so)."""

from __future__ import annotations

import json

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.core.config import Settings
from app.models import User
from app.models.usage import UsageRecord
from app.services import tts
from app.services.tts import language_of, speakable
from tests.conftest import AppFactory, add_mock_model, logged_in_client, make_settings
from tests.test_chat_memory import make_owner


def test_speakable_and_language() -> None:
    text = "# Title\n\nUse **this**:\n```py\nprint(1)\n```\nSee [docs](https://x.y) and `cfg`."
    assert speakable(text, 1000) == "Title Use this: See docs and cfg."
    assert speakable("a" * 50, 10) == "a" * 10
    assert language_of("Привет, как дела?") == "ru"
    assert language_of("こんにちは") == "ja"
    assert language_of("你好") == "zh"
    assert language_of("Hello there") == "en"


async def speak(app: FastAPI, owner: User, text: str) -> tts.Speech:
    async with app.state.db.sessionmaker() as db:
        return await tts.speak(db, app.state.gateway, app.state.settings, owner.id, text)


async def test_the_provider_speaks_and_the_call_is_counted(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)  # the mock provider also speaks
    speech = await speak(app, owner, "Как дела?")
    assert speech.engine == "provider" and speech.audio.startswith(b"ID3mock:coral:")
    with pytest.raises(tts.TtsUnavailable):
        await speak(app, owner, "```only code```")
    async with app.state.db.sessionmaker() as db:
        sources = (await db.execute(select(UsageRecord.source))).scalars().all()
    assert sources == ["voice"]


async def test_without_any_speech_service_it_says_so(app: FastAPI, owner: User) -> None:
    with pytest.raises(tts.TtsUnavailable) as caught:
        await speak(app, owner, "Hello")  # no provider at all
    assert caught.value.code == "tts_unavailable"


def _local_service(
    monkeypatch: pytest.MonkeyPatch, calls: list[dict[str, object]], reply: bytes
) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/v1/audio/speech"
        calls.append(json.loads(request.content))
        return httpx2.Response(200, content=reply)

    original = tts._local

    async def local(settings: Settings, text: str, transport: object) -> bytes:
        return await original(settings, text, httpx2.MockTransport(handler))

    monkeypatch.setattr(tts, "_local", local)


async def test_local_kokoro_first_for_its_languages(
    app_factory: AppFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, object]] = []
    _local_service(monkeypatch, calls, b"ID3kokoro")
    app = await app_factory(tts_url="http://tts:8880")
    owner = await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
    speech = await speak(app, owner, "Good morning, here is your video.")
    assert speech.engine == "local" and speech.audio == b"ID3kokoro"
    assert calls[-1]["voice"] == "af_heart" and calls[-1]["model"] == "kokoro"
    # Russian is not a Kokoro language: the provider speaks it.
    assert (await speak(app, owner, "Доброе утро")).engine == "provider" and len(calls) == 1


async def test_local_piper_speaks_russian(
    app_factory: AppFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#117: with TTS_LOCAL_MODEL=piper the local service speaks Russian and English."""
    calls: list[dict[str, object]] = []
    _local_service(monkeypatch, calls, b"ID3piper")
    app = await app_factory(
        tts_url="http://tts-ru:8890", tts_local_model="piper", tts_local_voice="auto"
    )
    owner = await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
    speech = await speak(app, owner, "Доброе утро, вот видео.")
    assert speech.engine == "local" and speech.audio == b"ID3piper"
    assert calls[-1] == {
        "model": "piper",
        "voice": "auto",
        "input": "Доброе утро, вот видео.",
        "response_format": "mp3",
    }
    # Japanese is not a Piper language here: the provider speaks it.
    assert (await speak(app, owner, "こんにちは")).engine == "provider" and len(calls) == 1


def test_local_languages_follow_the_engine() -> None:
    assert "ru" not in tts.local_languages(make_settings(tts_url="http://tts:8880"))
    piper = make_settings(tts_local_model="Piper", tts_local_voice="auto")
    assert tts.local_languages(piper) == ("ru", "en")
    assert tts.local_languages(make_settings(tts_local_languages="ru")) == ("ru",)
