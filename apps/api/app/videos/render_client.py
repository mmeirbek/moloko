"""The `render` service (apps/render): ffmpeg behind a tiny HTTP API on the internal network.

Every path sent is relative to the media volume both sides mount. Unset RENDER_URL = off.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx2

from app.core.config import Settings


class RenderFailed(Exception):
    """The render service refused or failed; the message is safe to show the owner."""


@dataclass(frozen=True)
class Probe:
    duration_s: float | None
    width: int | None
    height: int | None
    has_video: bool
    has_audio: bool


def _probe(data: dict[str, Any]) -> Probe:
    return Probe(
        duration_s=data.get("duration_s"),
        width=data.get("width"),
        height=data.get("height"),
        has_video=bool(data.get("has_video")),
        has_audio=bool(data.get("has_audio")),
    )


class RenderClient:
    def __init__(
        self, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self.url = settings.render_url.rstrip("/") if settings.render_url else None
        self._settings = settings
        self._transport = transport

    @property
    def configured(self) -> bool:
        return self.url is not None

    async def _post(
        self, path: str, body: dict[str, Any] | None, limit: float, method: str = "POST"
    ) -> dict[str, Any]:
        if self.url is None:
            raise RenderFailed("Video rendering is not switched on (RENDER_URL).")
        try:
            async with httpx2.AsyncClient(
                base_url=self.url,
                timeout=httpx2.Timeout(
                    limit, connect=self._settings.render_connect_timeout_seconds
                ),
                transport=self._transport,
            ) as client:
                resp = await client.request(method, path, json=body)
        except httpx2.HTTPError as exc:
            raise RenderFailed(
                f"The render service did not answer ({type(exc).__name__})."
            ) from exc
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if resp.status_code != 200:
            error = data.get("error") if isinstance(data, dict) else None
            message = error.get("message") if isinstance(error, dict) else None
            raise RenderFailed(str(message or f"The render service answered {resp.status_code}."))
        return data if isinstance(data, dict) else {}

    async def probe(self, path: str) -> Probe:
        return _probe(await self._post("/v1/probe", {"path": path}, 60))

    async def prepare_voice(self, src: str, dst: str) -> Probe:
        """Leading and trailing silence cut, one AAC track: what Whisper and the render read."""
        return _probe(await self._post("/v1/voice", {"src": src, "dst": dst}, 300))

    async def render(
        self, edl: dict[str, Any], out: str, poster: str, job: str | None = None
    ) -> dict[str, Any]:
        """``job`` names the render for ``progress`` and ``cancel`` while it runs."""
        return await self._post(
            "/v1/render",
            {"edl": edl, "out": out, "poster": poster, "job": job},
            self._settings.render_timeout_seconds,
        )

    async def progress(self, job: str) -> float:
        """0…1 of a running render's ffmpeg step."""
        data = await self._post(
            f"/v1/jobs/{job}", None, self._settings.render_connect_timeout_seconds, "GET"
        )
        return float(data.get("progress") or 0.0)

    async def cancel(self, job: str) -> None:
        """Kills the job's ffmpeg. Best effort: an unknown job (not started yet or already
        done) or a service that does not answer is not an error for the owner."""
        try:
            await self._post(
                f"/v1/jobs/{job}/cancel", None, self._settings.render_connect_timeout_seconds
            )
        except RenderFailed:
            return
