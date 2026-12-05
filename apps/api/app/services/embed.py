"""The local embedding model (`embed` in docker-compose, profile `embed`): Hugging Face
text-embeddings-inference serving ``EMBED_MODEL`` (BAAI/bge-m3) on this server's CPU. It
speaks the OpenAI ``/v1/embeddings`` shape and lives on the internal network only. Unset
``EMBED_URL`` = no local model (semantic search uses the owner's provider, as before).

Callers reach it with just ``Settings`` (search runs in the API, the worker and agent tools),
so the health answer is cached per address in this module.
"""

from __future__ import annotations

import time
from typing import Literal

import httpx2

from app.core.config import Settings

LocalEmbedStatus = Literal["off", "ready", "loading", "unreachable"]

# Tests swap in an httpx2.MockTransport here.
_transport: httpx2.AsyncBaseTransport | None = None
_health: dict[str, tuple[float, LocalEmbedStatus]] = {}


class LocalEmbedFailed(Exception):
    """The local service could not answer (down, timed out, server error, bad reply)."""


def configured(settings: Settings) -> bool:
    return bool(settings.embed_url)


def _client(settings: Settings, timeout: float) -> httpx2.AsyncClient:
    assert settings.embed_url
    return httpx2.AsyncClient(
        base_url=settings.embed_url.rstrip("/"),
        timeout=httpx2.Timeout(timeout, connect=settings.embed_connect_timeout_seconds),
        transport=_transport,
    )


def forget(settings: Settings | None = None) -> None:
    if settings is None or not settings.embed_url:
        _health.clear()
    else:
        _health.pop(settings.embed_url, None)


async def status(settings: Settings) -> LocalEmbedStatus:
    """What the service's /health says (200 = the model is loaded), cached briefly."""
    if not settings.embed_url:
        return "off"
    now = time.monotonic()
    cached = _health.get(settings.embed_url)
    if cached and cached[0] > now:
        return cached[1]
    result: LocalEmbedStatus
    try:
        async with _client(settings, settings.embed_connect_timeout_seconds) as client:
            resp = await client.get("/health")
        result = "ready" if resp.status_code == 200 else "loading"
    except httpx2.HTTPError:
        result = "unreachable"
    _health[settings.embed_url] = (now + settings.embed_health_cache_seconds, result)
    return result


async def embed(settings: Settings, texts: list[str]) -> tuple[list[list[float]], int]:
    """Vectors for ``texts`` (in order) and the tokens counted, a batch at a time."""
    vectors: list[list[float]] = []
    tokens = 0
    size = settings.embed_batch_size
    try:
        async with _client(settings, settings.embed_timeout_seconds) as client:
            for start in range(0, len(texts), size):
                batch = texts[start : start + size]
                resp = await client.post(
                    "/v1/embeddings", json={"model": settings.embed_model, "input": batch}
                )
                if resp.status_code != 200:
                    raise LocalEmbedFailed(f"HTTP {resp.status_code}")
                body = resp.json()
                rows = sorted(body["data"], key=lambda d: d["index"])
                got = [[float(v) for v in row["embedding"]] for row in rows]
                if len(got) != len(batch) or any(len(v) != settings.embed_dimensions for v in got):
                    raise LocalEmbedFailed("unexpected vectors (count or size)")
                vectors += got
                tokens += int((body.get("usage") or {}).get("prompt_tokens") or 0)
    except httpx2.HTTPError as exc:
        forget(settings)
        raise LocalEmbedFailed(type(exc).__name__) from exc
    except LocalEmbedFailed:
        forget(settings)
        raise
    except (ValueError, KeyError, TypeError) as exc:
        forget(settings)
        raise LocalEmbedFailed("bad response") from exc
    return vectors, tokens
