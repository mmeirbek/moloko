"""Subscription sign-ins (Claude Code, Codex) count as connected models without a button press.

The owner signs in on the server (``claude auth login`` / ChatGPT in the codex service); until
now moloko also wanted «Подключить» pressed in Settings before the plan's models appeared, so a
working sign-in still showed «ИИ-модель ещё не подключена» on the new-chat screen. When the
owner has no usable model at all, this adds the models of every signed-in subscription — once,
and never against the owner's own choice: a provider he switched off, or one whose models he
switched off, stays as it is.
"""

from __future__ import annotations

import asyncio
import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.models.provider import ModelConfig, Provider
from app.providers.base import ProviderError
from app.providers.gateway import ModelGateway
from app.providers.registry import available_kinds
from app.schemas.providers import ProviderCreate

log = logging.getLogger(__name__)

# kind → the provider's name when moloko adds it (the same names Settings uses).
SUBSCRIPTIONS: dict[str, str] = {"claude_code": "Claude Code", "codex": "Codex"}
# A sign-in check must not hold the new-chat screen for long.
CHECK_SECONDS = 8.0


async def connect_signed_in(
    db: AsyncSession, settings: Settings, gateway: ModelGateway, user_id: uuid.UUID
) -> int:
    """Adds the models of signed-in subscriptions that have none yet; returns how many."""
    from app.services.providers import ProviderService  # providers imports this module

    service = ProviderService(db, settings, gateway)
    kinds = [k for k in SUBSCRIPTIONS if k in available_kinds(settings)]
    added = 0
    for kind in kinds:
        provider = (
            await db.execute(
                select(Provider)
                .where(Provider.user_id == user_id, Provider.kind == kind)
                .order_by(Provider.created_at)
                .limit(1)
            )
        ).scalar_one_or_none()
        if provider is not None:
            if not provider.enabled:
                continue  # the owner switched it off
            count = await db.scalar(
                select(func.count()).where(ModelConfig.provider_id == provider.id)
            )
            if count:
                continue  # it has models (maybe switched off by the owner): his choice
        try:
            if not await asyncio.wait_for(_signed_in(kind, settings), CHECK_SECONDS):
                continue
            if provider is None:
                data = ProviderCreate.model_validate({"kind": kind, "name": SUBSCRIPTIONS[kind]})
                provider = await service.create(user_id, data)
            added += (await service.sync_models(user_id, provider.id)).added
        except (ProviderError, AppError, TimeoutError) as exc:
            log.info("subscription %s not connected: %s", kind, type(exc).__name__)
    return added


async def _signed_in(kind: str, settings: Settings) -> bool:
    """Whether the owner is signed in to this subscription on the server right now."""
    if kind == "claude_code":
        from app.claude_code.client import ClaudeCodeClient

        return (await ClaudeCodeClient(settings).status()).state == "signed_in"
    from app.codex.client import CodexClient

    status = await CodexClient(settings).status()
    return status.logged_in and status.mode == "chatgpt"  # an API key would bill per token
