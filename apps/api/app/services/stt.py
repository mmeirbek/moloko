"""The local speech-to-text service (`stt` in docker-compose: Whisper on this server's CPU,
`apps/stt`), used only for the video studio's caption timing (#68). It speaks the OpenAI
``/v1/audio/transcriptions`` shape and lives on the internal network only. It runs only with
the compose profile ``video``; unset ``STT_URL`` or a service that is not running = captions
are spread over the voice by word length instead, and the studio says so.
"""

from __future__ import annotations

import httpx2

from app.core.config import Settings
from app.core.errors import AppError


class LocalSttFailed(Exception):
    """The local service could not answer (down, timed out, server error)."""


class AudioUnreadable(AppError):
    status_code = 422
    code = "audio_unreadable"
    message = "The recording could not be read. Try recording again."


class LocalStt:
    def __init__(
        self, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self.url = settings.stt_url.rstrip("/") if settings.stt_url else None
        self.model = settings.stt_model
        self._settings = settings
        self._transport = transport

    @property
    def configured(self) -> bool:
        return self.url is not None

    async def ready(self) -> bool:
        """The service answers and its model is loaded or loadable (``/health`` says ready)."""
        if self.url is None:
            return False
        try:
            async with self._client(self._settings.stt_connect_timeout_seconds) as client:
                resp = await client.get("/health")
            return resp.status_code == 200 and resp.json().get("status") == "ready"
        except (httpx2.HTTPError, ValueError, AttributeError):
            return False

    def _client(self, timeout: float) -> httpx2.AsyncClient:
        assert self.url is not None
        return httpx2.AsyncClient(
            base_url=self.url,
            timeout=httpx2.Timeout(timeout, connect=self._settings.stt_connect_timeout_seconds),
            transport=self._transport,
        )

    async def words(
        self,
        audio: bytes,
        filename: str,
        content_type: str | None,
        language: str | None,
        prompt: str | None = None,
    ) -> tuple[list[tuple[str, float, float]], float]:
        """When each word was said (video captions, #68): ``([(word, start, end)], duration)``.
        ``prompt`` (the script) steers the spelling."""
        data: dict[str, str] = {
            "model": self.model,
            "response_format": "verbose_json",
            "timestamp_granularities[]": "word",
        }
        if language:
            data["language"] = language
        if prompt:
            data["prompt"] = prompt[:2000]
        files = {"file": (filename, audio, content_type or "application/octet-stream")}
        try:
            async with self._client(self._settings.stt_timeout_seconds) as client:
                resp = await client.post("/v1/audio/transcriptions", data=data, files=files)
        except httpx2.HTTPError as exc:
            raise LocalSttFailed(type(exc).__name__) from exc
        if resp.status_code in (400, 422):
            raise AudioUnreadable()
        if resp.status_code != 200:
            raise LocalSttFailed(f"HTTP {resp.status_code}")
        try:
            body = resp.json()
            words = [
                (str(w["word"]).strip(), float(w["start"]), float(w["end"]))
                for w in body.get("words") or []
                if str(w.get("word", "")).strip()
            ]
            return words, float(body.get("duration") or 0.0)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise LocalSttFailed("bad response") from exc
