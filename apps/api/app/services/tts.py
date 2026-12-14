"""Speech output (Sprint 15): moloko reads answers aloud.

Order: the local service (``TTS_URL``; CPU, internal network only) for the languages it
has — Kokoro (Kokoro-FastAPI, Apache-2.0; no Russian) or Piper with Russian and English
(apps/tts-piper, #117; ``TTS_LOCAL_MODEL=piper``) — else the owner's OpenAI provider
(``TTS_PROVIDER_MODEL``, the role's voice and manner); else ``TtsUnavailable`` and the app
uses the browser's own voice. Markdown is stripped first; text is clipped to ``TTS_MAX_CHARS``.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

import httpx2
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.events import bus
from app.providers.base import ProviderError
from app.providers.gateway import ModelGateway
from app.services.usage import BudgetExceeded, ModelUnpriced


class TtsUnavailable(AppError):
    status_code = 409
    code = "tts_unavailable"
    message = "No speech service is set up; the app reads it with the device's own voice."


@dataclass(frozen=True)
class Speech:
    audio: bytes
    media_type: str
    engine: str  # local | provider


_CODE = re.compile(r"```.*?```", re.DOTALL)
_INLINE = re.compile(r"`([^`]*)`")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_MARKS = re.compile(r"(^|\s)[#>*\-]+\s", re.MULTILINE)
_EMPHASIS = re.compile(r"[*_~]{1,3}")


def speakable(text: str, max_chars: int) -> str:
    """Markdown → plain text worth reading aloud (code blocks are skipped)."""
    text = _CODE.sub(" ", text)
    text = _LINK.sub(r"\1", text)
    text = _INLINE.sub(r"\1", text)
    text = _MARKS.sub(" ", text)
    text = _EMPHASIS.sub("", text)
    text = " ".join(text.split())
    return text[:max_chars]


def language_of(text: str) -> str:
    """A rough guess, enough to pick an engine: Cyrillic → ru, kana → ja, Han → zh, else en."""
    sample = text[:400]
    if re.search(r"[Ѐ-ӿ]", sample):
        return "ru"
    if re.search(r"[぀-ヿ]", sample):
        return "ja"
    if re.search(r"[一-鿿]", sample):
        return "zh"
    return "en"


KOKORO_LANGUAGES = ("en", "es", "fr", "hi", "it", "ja", "pt", "zh")
PIPER_LANGUAGES = ("ru", "en")


def _is_piper(settings: Settings) -> bool:
    return settings.tts_local_model.strip().lower() == "piper"


def local_languages(settings: Settings) -> tuple[str, ...]:
    """The languages the local service reads (``TTS_LOCAL_LANGUAGES``, else the engine's)."""
    if settings.tts_local_languages:
        return tuple(settings.tts_local_languages)
    return PIPER_LANGUAGES if _is_piper(settings) else KOKORO_LANGUAGES


def local_voice(settings: Settings, role_voice: str | None) -> str:
    """Piper maps a role's voice (coral, onyx…) to its female/male voices; Kokoro does not
    know those names, so it gets ``TTS_LOCAL_VOICE`` unless told otherwise."""
    use_role = settings.tts_local_role_voice
    if use_role is None:
        use_role = _is_piper(settings)
    return (role_voice if use_role and role_voice else None) or settings.tts_local_voice


async def _local(
    settings: Settings,
    text: str,
    transport: httpx2.AsyncBaseTransport | None,
    voice: str | None = None,
) -> bytes:
    assert settings.tts_url
    async with httpx2.AsyncClient(
        base_url=settings.tts_url.rstrip("/"),
        timeout=settings.tts_timeout_seconds,
        transport=transport,
    ) as client:
        resp = await client.post(
            "/v1/audio/speech",
            json={
                "model": settings.tts_local_model,
                "voice": voice or settings.tts_local_voice,
                "input": text,
                "response_format": "mp3",
            },
        )
        resp.raise_for_status()
        return resp.content


async def speak(
    db: AsyncSession,
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    text: str,
    *,
    voice: str | None = None,
    manner: str | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> Speech:
    from app.services import ai_services

    clean = speakable(text, settings.tts_max_chars)
    if not clean:
        raise TtsUnavailable("There is nothing to read aloud.", code="tts_empty", status_code=422)
    lang = language_of(clean)
    if settings.tts_url and lang in local_languages(settings):
        try:
            audio = await _local(settings, clean, transport, local_voice(settings, voice))
            return Speech(audio, "audio/mpeg", "local")
        except httpx2.HTTPError:
            pass  # fall through to the provider
    try:
        target = await ai_services.resolve(db, gateway, settings, user_id)
    except ai_services.AiServiceUnavailable:
        raise TtsUnavailable() from None
    model = settings.tts_provider_model
    try:
        await ai_services.ensure_within_budget(db, settings, user_id, target, model)
    except (BudgetExceeded, ModelUnpriced) as exc:
        raise TtsUnavailable(
            f"{exc.message} The app reads it with the device's own voice."
        ) from None
    client = ai_services.adapter(gateway, target)
    try:
        audio = await client.speak(
            clean,
            model,
            voice or settings.tts_provider_voice,
            manner,
        )
    except ProviderError:
        raise TtsUnavailable(
            "The speech service did not answer; the app reads it with the device's own voice."
        ) from None
    finally:
        await client.aclose()
    # Speech is priced per character of text: the provider reports no tokens for it.
    await ai_services.record_call(db, settings, user_id, target, "voice", model, len(clean))
    await bus.commit(db)
    return Speech(audio, "audio/mpeg", "provider")
