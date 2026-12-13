"""Model Gateway: the single entry point the rest of the app uses to call models.

* resolves which provider/model to use (per conversation or per agent),
* decrypts credentials just-in-time (never logged, never returned to clients),
* bounded retries with exponential backoff for retryable errors — before the first
  streamed token only (a half-streamed answer is never silently restarted), and never for
  a whole answer that timed out (it may be billed already),
* token usage and approximate cost (owner prices, else the built-in list — see
  ``providers/pricing.py``).
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.crypto import SecretBox
from app.core.errors import AppError
from app.models.provider import ModelConfig, Provider
from app.providers.base import (
    ChatChunk,
    ChatRequest,
    ChatResult,
    ModelProvider,
    ProviderError,
    Usage,
    result_chunks,
)
from app.providers.pricing import Price, cost_of, load_catalog, price_for
from app.providers.registry import build_provider, env_api_key

logger = logging.getLogger("moloko.gateway")

# Provider error texts sometimes echo (partially masked) keys; never let them reach logs.
_SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_\-*.]{6,}|[A-Za-z0-9_\-]{32,})")


def redact(text: str) -> str:
    return _SECRET_RE.sub("[redacted]", text)


T = TypeVar("T")
ProviderFactory = Callable[..., ModelProvider]


class NoModelConfigured(AppError):
    status_code = 409
    code = "no_model_configured"
    message = "No AI model is available. Add a provider and enable a model in Settings."


class PaidKeysDisabled(AppError):
    status_code = 409
    code = "paid_keys_disabled"
    message = (
        "Paid API keys are switched off on this server (ALLOW_PAID_API_KEYS): use Codex with "
        "your ChatGPT sign-in, a free platform or a local model."
    )


class ModelUnavailable(AppError):
    status_code = 409
    code = "model_unavailable"
    message = "The selected model is disabled or its provider is turned off."


class ProviderDisabled(AppError):
    """The model to use exists but its provider is switched off: «turn it on» is the fix, not
    «add a provider» (a signed-in subscription the owner switched off looked unconfigured)."""

    status_code = 409
    code = "provider_disabled"

    def __init__(self, provider: Provider) -> None:
        super().__init__(
            f"The provider «{provider.name}» is switched off. Turn it on in Settings → AI.",
            details={"provider_id": str(provider.id), "provider_name": provider.name},
        )


@dataclass(frozen=True)
class ModelTarget:
    """Everything needed to call one model. ``api_key`` is excluded from repr/logs."""

    model_config_id: uuid.UUID
    provider_id: uuid.UUID
    provider_kind: str
    provider_name: str
    model: str
    base_url: str | None
    input_price_per_mtok: Decimal | None
    output_price_per_mtok: Decimal | None
    params: dict[str, Any]
    api_key: str | None = field(default=None, repr=False)
    # Resolved by the gateway (owner price → built-in list → free); None = unknown.
    price: Price | None = None


def target_price(target: ModelTarget, catalog_path: str | None = None) -> Price | None:
    if target.price is not None:
        return target.price
    return price_for(
        provider_kind=target.provider_kind,
        model=target.model,
        base_url=target.base_url,
        input_price_per_mtok=target.input_price_per_mtok,
        output_price_per_mtok=target.output_price_per_mtok,
        catalog=load_catalog(catalog_path),
    )


def estimate_cost(target: ModelTarget, usage: Usage) -> Decimal | None:
    return cost_of(
        target_price(target),
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_write_tokens=usage.cache_write_tokens,
        cache_read_tokens=usage.cache_read_tokens,
    )


class ModelGateway:
    def __init__(
        self,
        settings: Settings,
        *,
        provider_factory: ProviderFactory = build_provider,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.settings = settings
        self.secrets = SecretBox(
            settings.app_encryption_key.get_secret_value() if settings.app_encryption_key else None
        )
        self._factory = provider_factory
        self._sleep = sleep

    # --- resolution ------------------------------------------------------------

    async def resolve(
        self, db: AsyncSession, user_id: uuid.UUID, model_config_id: uuid.UUID | None
    ) -> ModelTarget:
        """Pick the requested model, else the default, else the first enabled one."""
        query = (
            select(ModelConfig)
            .join(Provider, ModelConfig.provider_id == Provider.id)
            .where(ModelConfig.user_id == user_id)
        )
        if model_config_id is not None:
            config = (
                await db.execute(query.where(ModelConfig.id == model_config_id))
            ).scalar_one_or_none()
            if config is None:
                raise ModelUnavailable("The selected model no longer exists.")
            if config.enabled and not config.provider.enabled:
                raise ProviderDisabled(config.provider)
            if not config.enabled:
                raise ModelUnavailable()
        else:
            usable = query.where(ModelConfig.enabled.is_(True), Provider.enabled.is_(True))
            config = (
                await db.execute(
                    usable.order_by(ModelConfig.is_default.desc(), ModelConfig.created_at).limit(1)
                )
            ).scalar_one_or_none()
            if config is None:
                off = (
                    await db.execute(
                        query.where(ModelConfig.enabled.is_(True), Provider.enabled.is_(False))
                        .order_by(ModelConfig.is_default.desc(), ModelConfig.created_at)
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if off is not None:
                    raise ProviderDisabled(off.provider)
                raise NoModelConfigured()
        return self.target_for(config)

    def target_for(self, config: ModelConfig) -> ModelTarget:
        provider = config.provider
        from app.providers.registry import paid_blocked

        if paid_blocked(self.settings, provider.kind, provider.base_url, config.model):
            raise PaidKeysDisabled()
        api_key = (
            self.secrets.decrypt(provider.api_key_encrypted)
            if provider.api_key_encrypted
            else env_api_key(provider.kind, self.settings)
        )
        return ModelTarget(
            model_config_id=config.id,
            provider_id=provider.id,
            provider_kind=provider.kind,
            provider_name=provider.name,
            model=config.model,
            base_url=provider.base_url,
            input_price_per_mtok=config.input_price_per_mtok,
            output_price_per_mtok=config.output_price_per_mtok,
            params=dict(config.params or {}),
            api_key=api_key,
            price=price_for(
                provider_kind=provider.kind,
                model=config.model,
                base_url=provider.base_url,
                input_price_per_mtok=config.input_price_per_mtok,
                output_price_per_mtok=config.output_price_per_mtok,
                catalog=load_catalog(self.settings.price_catalog_path),
            ),
        )

    def adapter(self, kind: str, api_key: str | None, base_url: str | None) -> ModelProvider:
        return self._factory(kind, api_key=api_key, base_url=base_url, settings=self.settings)

    def _adapter_for(self, target: ModelTarget) -> ModelProvider:
        return self.adapter(target.provider_kind, target.api_key, target.base_url)

    def with_defaults(self, target: ModelTarget, req: ChatRequest) -> ChatRequest:
        max_tokens = (
            req.max_tokens
            or target.params.get("max_tokens")
            or self.settings.chat_max_output_tokens
        )
        temperature = (
            req.temperature if req.temperature is not None else target.params.get("temperature")
        )
        return replace(req, model=target.model, max_tokens=int(max_tokens), temperature=temperature)

    # --- calls -----------------------------------------------------------------

    async def _backoff(self, attempt: int) -> None:
        base = self.settings.provider_retry_base_delay_seconds
        await self._sleep(base * (2**attempt) * (0.5 + random.random() / 2))  # noqa: S311

    async def _with_retries(self, target: ModelTarget, call: Callable[[], Awaitable[T]]) -> T:
        attempt = 0
        while True:
            try:
                return await call()
            except ProviderError as exc:
                self._log_error(target, exc, attempt)
                # A whole answer that timed out may still be generated and billed: asking
                # again would pay for it twice. The caller counts it as an estimate.
                if (
                    not exc.retryable
                    or exc.kind == "timeout"
                    or attempt >= self.settings.provider_max_retries
                ):
                    raise
            await self._backoff(attempt)
            attempt += 1

    async def complete(self, target: ModelTarget, req: ChatRequest) -> ChatResult:
        request = self.with_defaults(target, req)

        async def call() -> ChatResult:
            adapter = self._adapter_for(target)
            try:
                return await adapter.complete(request)
            finally:
                await adapter.aclose()

        return await self._with_retries(target, call)

    async def stream(self, target: ModelTarget, req: ChatRequest) -> AsyncIterator[ChatChunk]:
        request = self.with_defaults(target, req)
        # A model marked `stream_tools: false` answers a request with tools all at once.
        if request.tools and target.params.get("stream_tools") is False:
            for chunk in result_chunks(await self.complete(target, req)):
                yield chunk
            return
        attempt = 0
        while True:
            adapter = self._adapter_for(target)
            started = False
            try:
                async for chunk in adapter.stream(request):
                    started = True
                    yield chunk
                return
            except ProviderError as exc:
                self._log_error(target, exc, attempt)
                # Some compatible platforms refuse streaming together with tools: ask once
                # more without streaming. Never after a token (no half-streamed restarts).
                if request.tools and not started and exc.kind == "bad_request":
                    break
                if started or not exc.retryable or attempt >= self.settings.provider_max_retries:
                    raise
            finally:
                await adapter.aclose()
            await self._backoff(attempt)
            attempt += 1
        for chunk in result_chunks(await self.complete(target, req)):
            yield chunk

    async def warm(self, target: ModelTarget) -> bool:
        """Get ready for a spoken answer with this model (voice mode opened). False when the
        provider has nothing to warm up."""
        adapter = self._adapter_for(target)
        try:
            warm = getattr(adapter, "warm", None)
            return bool(await warm(target.model)) if warm is not None else False
        except ProviderError:
            return False
        finally:
            await adapter.aclose()

    async def list_models(self, kind: str, api_key: str | None, base_url: str | None) -> list[Any]:
        adapter = self.adapter(kind, api_key, base_url)
        try:
            return await adapter.list_models()
        finally:
            await adapter.aclose()

    def _log_error(self, target: ModelTarget, exc: ProviderError, attempt: int) -> None:
        logger.warning(
            "provider_error",
            extra={
                "provider": target.provider_kind,
                "model": target.model,
                "kind": exc.kind,
                "attempt": attempt,
                "detail": redact(exc.detail or "")[:300],
            },
        )
