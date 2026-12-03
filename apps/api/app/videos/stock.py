"""Stock clips from Pexels and Pixabay (both free for commercial use), only when the owner set
a key (PEXELS_API_KEY / PIXABAY_API_KEY). Without keys the pipeline uses the owner's own clips
and plain colour backgrounds.

Search results are cached for VIDEO_STOCK_CACHE_SECONDS (Pixabay's API terms ask for 24 h);
the cache is Valkey, a cache only. Downloads go only to the providers' own HTTPS hosts and stop
at VIDEO_STOCK_MAX_BYTES. Every clip keeps its author, page and licence in ``media_assets``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2
from redis.asyncio import Redis

from app.core.config import Settings

logger = logging.getLogger("moloko.videos.stock")

LICENCES = {
    "pexels": "Pexels License (free to use, attribution appreciated)",
    "pixabay": "Pixabay Content License",
}
DOWNLOAD_HOSTS = ("pexels.com", "vimeo.com", "pixabay.com")
MIN_SIDE = 720  # the smallest rendition still sharp enough for 1080x1920 after a crop


class StockFailed(Exception):
    """Search or download failed; the message is safe to show."""


@dataclass(frozen=True)
class StockClip:
    provider: str
    id: str
    preview_url: str
    page_url: str
    author: str
    width: int
    height: int
    duration_s: float
    download_url: str


def providers(settings: Settings) -> list[str]:
    return [
        name
        for name, key in (
            ("pexels", settings.pexels_api_key),
            ("pixabay", settings.pixabay_api_key),
        )
        if key is not None
    ]


def _rendition(files: list[tuple[int, int, str]]) -> tuple[int, int, str] | None:
    """The smallest file whose short side is at least MIN_SIDE, else the largest one."""
    usable = [f for f in files if f[2].startswith("https://")]
    if not usable:
        return None
    sharp = sorted((f for f in usable if min(f[0], f[1]) >= MIN_SIDE), key=lambda f: f[0] * f[1])
    return sharp[0] if sharp else max(usable, key=lambda f: f[0] * f[1])


def parse_pexels(data: dict[str, Any]) -> list[StockClip]:
    out: list[StockClip] = []
    for video in data.get("videos") or []:
        if not isinstance(video, dict):
            continue
        files = [
            (int(f.get("width") or 0), int(f.get("height") or 0), str(f.get("link") or ""))
            for f in video.get("video_files") or []
            if isinstance(f, dict) and f.get("file_type") == "video/mp4"
        ]
        best = _rendition(files)
        if best is None:
            continue
        user = video.get("user")
        user = user if isinstance(user, dict) else {}
        out.append(
            StockClip(
                provider="pexels",
                id=str(video.get("id")),
                preview_url=str(video.get("image") or ""),
                page_url=str(video.get("url") or ""),
                author=str(user.get("name") or ""),
                width=best[0],
                height=best[1],
                duration_s=float(video.get("duration") or 0),
                download_url=best[2],
            )
        )
    return out


def parse_pixabay(data: dict[str, Any]) -> list[StockClip]:
    out: list[StockClip] = []
    for hit in data.get("hits") or []:
        if not isinstance(hit, dict) or not isinstance(hit.get("videos"), dict):
            continue
        renditions = [v for v in hit["videos"].values() if isinstance(v, dict)]
        files = [
            (int(v.get("width") or 0), int(v.get("height") or 0), str(v.get("url") or ""))
            for v in renditions
        ]
        best = _rendition(files)
        if best is None:
            continue
        thumb = next((str(v["thumbnail"]) for v in renditions if v.get("thumbnail")), "")
        out.append(
            StockClip(
                provider="pixabay",
                id=str(hit.get("id")),
                preview_url=thumb,
                page_url=str(hit.get("pageURL") or ""),
                author=str(hit.get("user") or ""),
                width=best[0],
                height=best[1],
                duration_s=float(hit.get("duration") or 0),
                download_url=best[2],
            )
        )
    return out


def portrait_first(clips: list[StockClip]) -> list[StockClip]:
    return sorted(clips, key=lambda c: 0 if c.height > c.width else 1)


async def _search_one(
    settings: Settings,
    provider: str,
    query: str,
    transport: httpx2.AsyncBaseTransport | None,
) -> list[StockClip]:
    async with httpx2.AsyncClient(timeout=20, transport=transport) as client:
        if provider == "pexels":
            assert settings.pexels_api_key is not None
            resp = await client.get(
                "https://api.pexels.com/videos/search",
                params={"query": query, "orientation": "portrait", "per_page": 12},
                headers={"Authorization": settings.pexels_api_key.get_secret_value()},
            )
        else:
            assert settings.pixabay_api_key is not None
            resp = await client.get(
                "https://pixabay.com/api/videos/",
                params={
                    "key": settings.pixabay_api_key.get_secret_value(),
                    "q": query[:100],
                    "per_page": 12,
                    "safesearch": "true",
                },
            )
    if resp.status_code != 200:
        raise StockFailed(f"{provider} answered HTTP {resp.status_code}.")
    data = resp.json()
    if not isinstance(data, dict):
        return []
    return parse_pexels(data) if provider == "pexels" else parse_pixabay(data)


async def search(
    settings: Settings,
    query: str,
    *,
    redis: Redis | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> list[StockClip]:
    """Every configured provider, portrait clips first. A provider that fails is skipped
    (logged); StockFailed only when all of them failed."""
    query = " ".join(query.split())[:100]
    if not query:
        return []
    found: list[StockClip] = []
    errors: list[str] = []
    for provider in providers(settings):
        key = f"moloko:video-stock:{provider}:{query.lower()}"
        cached = None
        if redis is not None:
            try:
                cached = await redis.get(key)
            except Exception:  # noqa: BLE001 — a cache only
                cached = None
        if cached:
            found.extend(StockClip(**item) for item in json.loads(cached))
            continue
        try:
            clips = await _search_one(settings, provider, query, transport)
        except (httpx2.HTTPError, ValueError, StockFailed) as exc:
            logger.warning("stock_search_failed", extra={"provider": provider, "error": str(exc)})
            errors.append(provider)
            continue
        found.extend(clips)
        if redis is not None and settings.video_stock_cache_seconds:
            with contextlib.suppress(Exception):  # a cache only
                await redis.set(
                    key,
                    json.dumps([asdict(c) for c in clips]),
                    ex=settings.video_stock_cache_seconds,
                )
    if errors and not found and len(errors) == len(providers(settings)):
        raise StockFailed("The stock video services did not answer.")
    return portrait_first(found)


def _allowed(url: str) -> bool:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(
        host == h or host.endswith("." + h) for h in DOWNLOAD_HOSTS
    )


async def download(
    settings: Settings,
    clip: StockClip,
    dest: Path,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> int:
    """Save the clip to ``dest`` (bytes written). Follows redirects only to the providers'
    own hosts; stops at VIDEO_STOCK_MAX_BYTES."""
    url = clip.download_url
    limit = settings.video_stock_max_bytes
    await asyncio.to_thread(dest.parent.mkdir, parents=True, exist_ok=True)
    async with httpx2.AsyncClient(timeout=120, transport=transport) as client:
        for _ in range(5):
            if not _allowed(url):
                raise StockFailed("The stock clip is not on the provider's own host.")
            resp = await client.send(client.build_request("GET", url), stream=True)
            try:
                if resp.is_redirect:
                    url = str(resp.next_request.url) if resp.next_request else ""
                    continue
                if resp.status_code != 200:
                    raise StockFailed(f"The stock clip answered HTTP {resp.status_code}.")
                size = 0
                with dest.open("wb") as fh:
                    async for chunk in resp.aiter_bytes():
                        size += len(chunk)
                        if size > limit:
                            raise StockFailed(
                                "The stock clip is larger than VIDEO_STOCK_MAX_BYTES."
                            )
                        fh.write(chunk)
                return size
            except BaseException:
                await asyncio.to_thread(dest.unlink, missing_ok=True)
                raise
            finally:
                await resp.aclose()
    raise StockFailed("Too many redirects.")
