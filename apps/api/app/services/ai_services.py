"""Semantic search, and the provider behind the video studio's synthesized voice-over.

Semantic search uses the local embedding model (`embed`, EMBED_URL) first, else an
OpenAI-type provider chosen in Settings → Search (or the first enabled one; official API key,
spec 13.5). Anthropic has no embedding or speech API, so it cannot serve these.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.models.provider import Provider
from app.models.system import SystemSetting
from app.models.usage import UsageRecord
from app.providers.gateway import ModelGateway
from app.providers.pricing import Price, load_catalog, price_for
from app.providers.registry import env_api_key, paid_blocked
from app.services import embed as local_embed
from app.services import owner_settings, usage

SETTINGS_KEY = "ai_services"
CAPABLE_KINDS = ("openai", "mock")


class AiServiceUnavailable(AppError):
    status_code = 409
    code = "ai_service_unavailable"
    message = "Smart search needs an OpenAI provider (Settings → AI providers)."


class AuxProvider(Protocol):
    async def embed(
        self, texts: list[str], model: str, dimensions: int | None = None
    ) -> tuple[list[list[float]], int | None]: ...

    async def speak(
        self, text: str, model: str, voice: str, instructions: str | None = None
    ) -> bytes: ...

    async def aclose(self) -> None: ...


@dataclass(frozen=True)
class AuxTarget:
    provider_id: uuid.UUID
    kind: str
    name: str
    base_url: str | None
    embedding_model: str
    embedding_dimensions: int
    semantic_search: bool
    api_key: str | None = field(default=None, repr=False)


async def load_settings(db: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    row = (
        await db.execute(
            select(SystemSetting).where(
                SystemSetting.user_id == user_id, SystemSetting.key == SETTINGS_KEY
            )
        )
    ).scalar_one_or_none()
    return dict(row.value or {}) if row else {}


async def save_settings(db: AsyncSession, user_id: uuid.UUID, value: dict[str, Any]) -> None:
    row = (
        await db.execute(
            select(SystemSetting)
            .where(SystemSetting.user_id == user_id, SystemSetting.key == SETTINGS_KEY)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        db.add(SystemSetting(user_id=user_id, key=SETTINGS_KEY, value=value))
    else:
        row.value = value


async def resolve(
    db: AsyncSession, gateway: ModelGateway, settings: Settings, user_id: uuid.UUID
) -> AuxTarget:
    settings = await owner_settings.effective(db, user_id, settings)  # paid keys may be off
    chosen = await load_settings(db, user_id)
    query = select(Provider).where(
        Provider.user_id == user_id,
        Provider.enabled.is_(True),
        Provider.kind.in_(CAPABLE_KINDS),
    )
    provider = None
    if chosen.get("provider_id"):
        provider = (
            await db.execute(query.where(Provider.id == uuid.UUID(chosen["provider_id"])))
        ).scalar_one_or_none()
    if provider is not None and paid_blocked(settings, provider.kind, provider.base_url):
        provider = None  # chosen earlier, now switched off
    if provider is None:  # the first suitable provider (real ones before the mock)
        rows = [
            p
            for p in (await db.execute(query.order_by(Provider.created_at))).scalars()
            if not paid_blocked(settings, p.kind, p.base_url)
        ]
        provider = next((p for p in rows if p.kind != "mock"), rows[0] if rows else None)
    if provider is None:
        raise AiServiceUnavailable()
    api_key = (
        gateway.secrets.decrypt(provider.api_key_encrypted)
        if provider.api_key_encrypted
        else env_api_key(provider.kind, settings)
    )
    return AuxTarget(
        provider_id=provider.id,
        kind=provider.kind,
        name=provider.name,
        base_url=provider.base_url,
        embedding_model=chosen.get("embedding_model") or settings.embedding_model,
        embedding_dimensions=int(
            chosen.get("embedding_dimensions") or settings.embedding_dimensions
        ),
        semantic_search=bool(chosen.get("semantic_search", True)),
        api_key=api_key,
    )


def adapter(gateway: ModelGateway, target: AuxTarget) -> AuxProvider:
    return gateway.adapter(target.kind, target.api_key, target.base_url)  # type: ignore[return-value]


def service_price(settings: Settings, target: AuxTarget, model: str) -> Price | None:
    """The list price of an embedding or speech model on this provider (None = unknown)."""
    return price_for(
        provider_kind=target.kind,
        model=model,
        base_url=target.base_url,
        input_price_per_mtok=None,
        output_price_per_mtok=None,
        catalog=load_catalog(settings.price_catalog_path),
    )


async def ensure_within_budget(
    db: AsyncSession, settings: Settings, user_id: uuid.UUID, target: AuxTarget, model: str
) -> None:
    """Before a call to the provider: the monthly limit stops it like a chat answer (and,
    with "stop at the limit" on, an unpriced model is refused)."""
    await usage.ensure_price_within_budget(db, user_id, service_price(settings, target, model))


async def record_call(
    db: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    target: AuxTarget,
    source: str,
    model: str,
    input_units: int | None,
    output_units: int | None = 0,
) -> None:
    """The call goes to Costs, priced, and counts against the monthly limit."""
    await usage.record_service_call(
        db,
        user_id=user_id,
        provider_kind=target.kind,
        model=model,
        price=service_price(settings, target, model),
        source=source,
        input_units=input_units,
        output_units=output_units,
    )


@dataclass(frozen=True)
class Embedder:
    """Who turns text into vectors for search, and the tag those vectors carry in
    ``search_chunks.model`` (a query is compared only with chunks of the same tag).

    ``ready=False``: the local model is configured but not answering right now. The index
    then keeps its local vectors and adds none (no switch to the provider and back, which
    would re-embed everything twice and cost money)."""

    engine: Literal["local", "provider"]
    model: str
    dimensions: int
    ready: bool = True
    target: AuxTarget | None = None


def local_tag(settings: Settings) -> str:
    return f"local:{settings.embed_model}"


def provider_embedder(target: AuxTarget) -> Embedder:
    return Embedder("provider", target.embedding_model, target.embedding_dimensions, True, target)


async def embedder(
    db: AsyncSession,
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    *,
    fallback: bool = False,
) -> Embedder | None:
    """The embedder for search, or None (search by meaning switched off, or nothing can
    embed). The local model when EMBED_URL is set; when it is set but not ready, a
    not-ready local embedder — or, with ``fallback`` (a query), the provider."""
    chosen = await load_settings(db, user_id)
    if not bool(chosen.get("semantic_search", True)):
        return None
    if local_embed.configured(settings):
        local = Embedder("local", local_tag(settings), settings.embed_dimensions)
        if await local_embed.status(settings) == "ready":
            return local
        if not fallback:
            return Embedder(local.engine, local.model, local.dimensions, ready=False)
    try:
        return provider_embedder(await resolve(db, gateway, settings, user_id))
    except AiServiceUnavailable:
        return None


async def embed_texts(
    db: AsyncSession,
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    engine: Embedder,
    texts: list[str],
) -> list[list[float]]:
    """Vectors for ``texts``; the call goes to Costs (local: free, cost 0). The caller
    commits. Raises on failure (local: LocalEmbedFailed; provider: its error)."""
    if engine.engine == "local":
        vectors, tokens = await local_embed.embed(settings, texts)
        db.add(
            UsageRecord(
                user_id=user_id,
                source="search",
                provider_kind="local",
                model=settings.embed_model,
                input_tokens=tokens,
                output_tokens=0,
                cost_usd=Decimal(0),
            )
        )
        return vectors
    target = engine.target
    assert target is not None
    await ensure_within_budget(db, settings, user_id, target, target.embedding_model)
    client = adapter(gateway, target)
    try:
        vectors, used = await client.embed(
            texts, target.embedding_model, target.embedding_dimensions
        )
    finally:
        await client.aclose()
    await record_call(db, settings, user_id, target, "search", target.embedding_model, used)
    return vectors
