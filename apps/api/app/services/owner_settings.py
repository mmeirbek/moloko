"""The owner's own values for switches that otherwise only live in .env.

One ``system_settings`` row holds what the owner chose in Settings (the background model,
the switches under «Дополнительно»); a key that is absent means "as the server's .env says".
Code that uses one of these values per request or job calls ``effective`` once and reads the
returned settings.
Two exceptions: ALLOW_PAID_API_KEYS in .env is a ceiling (the owner can only switch paid keys
off), and the approval lifetime stays within ``APPROVAL_TTL_BOUNDS``.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.models.provider import ModelConfig, Provider
from app.models.system import SystemSetting
from app.providers.gateway import ModelGateway, ModelTarget
from app.schemas.owner_settings import (
    MinutesChoice,
    ModelChoice,
    OwnerSettingsOut,
    ServerOnly,
    SwitchChoice,
)
from app.services.audit import AuditService

logger = logging.getLogger(__name__)

SETTINGS_KEY = "owner_settings"

MODEL_FIELDS = ("background_model",)
SWITCH_FIELDS = (
    "chat_auto_handoff",
    "projects_auto_enabled",
    "chat_recall_enabled",
    "chat_github_tools",
    "memory_episodes",
    "profile_enabled",
    "chess_coach_enabled",
    "chess_review_enabled",
)
APPROVAL_TTL_BOUNDS = (5, 7 * 24 * 60)  # minutes: 5 minutes … 7 days
FIELDS = (*MODEL_FIELDS, *SWITCH_FIELDS, "approval_ttl_minutes", "allow_paid_api_keys")


async def load(db: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    """The owner's choices only (absent = the server's value)."""
    row = (
        await db.execute(
            select(SystemSetting).where(
                SystemSetting.user_id == user_id, SystemSetting.key == SETTINGS_KEY
            )
        )
    ).scalar_one_or_none()
    return {k: v for k, v in (row.value or {}).items() if k in FIELDS} if row else {}


async def update(db: AsyncSession, user_id: uuid.UUID, changes: dict[str, Any]) -> None:
    """Apply ``changes`` (already validated); None = back to the server's value. Flushes."""
    row = (
        await db.execute(
            select(SystemSetting)
            .where(SystemSetting.user_id == user_id, SystemSetting.key == SETTINGS_KEY)
            .with_for_update()
        )
    ).scalar_one_or_none()
    value = dict(row.value or {}) if row is not None else {}
    for key, v in changes.items():
        if v is None:
            value.pop(key, None)
        else:
            value[key] = v
    if row is None:
        db.add(SystemSetting(user_id=user_id, key=SETTINGS_KEY, value=value))
    else:
        row.value = value
    await db.flush()


def apply(settings: Settings, chosen: dict[str, Any]) -> Settings:
    """``settings`` with the owner's choices on top."""
    update: dict[str, Any] = {}
    for key in MODEL_FIELDS:
        if isinstance(chosen.get(key), str) and chosen[key].strip():
            update[key] = chosen[key].strip()
    for key in SWITCH_FIELDS:
        if isinstance(chosen.get(key), bool):
            update[key] = chosen[key]
    ttl = chosen.get("approval_ttl_minutes")
    if isinstance(ttl, int) and not isinstance(ttl, bool):
        low, high = APPROVAL_TTL_BOUNDS
        update["approval_ttl_minutes"] = min(max(ttl, low), high)
    if chosen.get("allow_paid_api_keys") is False:  # .env is the ceiling: only ever tighter
        update["allow_paid_api_keys"] = False
    return settings.model_copy(update=update) if update else settings


async def effective(db: AsyncSession, user_id: uuid.UUID, settings: Settings) -> Settings:
    """The settings this owner's request or job runs with."""
    return apply(settings, await load(db, user_id))


async def paid_keys_off(db: AsyncSession, user_id: uuid.UUID) -> bool:
    """The owner switched paid API keys off (.env's own switch is checked by the gateway)."""
    return (await load(db, user_id)).get("allow_paid_api_keys") is False


async def background_target(
    db: AsyncSession,
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    fallback: ModelTarget | None = None,
) -> ModelTarget:
    """The model for everything moloko does by itself: the owner's background model (one of
    their enabled models, by name), else ``fallback`` (a chat's own model), else the default
    model. A name no enabled model has falls back too, with a warning."""
    name = (await effective(db, user_id, settings)).background_model.strip()
    default = fallback or await gateway.resolve(db, user_id, None)
    if not name or name == default.model:
        return default
    config = (
        await db.execute(
            select(ModelConfig)
            .join(Provider, ModelConfig.provider_id == Provider.id)
            .where(
                ModelConfig.user_id == user_id,
                ModelConfig.model == name,
                ModelConfig.enabled.is_(True),
                Provider.enabled.is_(True),
            )
            .order_by(ModelConfig.is_default.desc(), ModelConfig.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    if config is None:
        logger.warning("background_model_missing", extra={"model": name})
        return default
    return gateway.target_for(config)


class UnknownModel(AppError):
    status_code = 422
    code = "unknown_model"
    message = "None of your enabled models has this name (Settings → AI models)."


def overview(settings: Settings, chosen: dict[str, Any]) -> OwnerSettingsOut:
    mine = apply(settings, chosen)
    low, high = APPROVAL_TTL_BOUNDS
    return OwnerSettingsOut(
        background_model=ModelChoice(
            value=mine.background_model,
            server=settings.background_model,
            mine="background_model" in chosen,
        ),
        switches={
            k: SwitchChoice(value=getattr(mine, k), server=getattr(settings, k), mine=k in chosen)
            for k in SWITCH_FIELDS
        },
        approval_ttl_minutes=MinutesChoice(
            value=mine.approval_ttl_minutes,
            server=settings.approval_ttl_minutes,
            mine="approval_ttl_minutes" in chosen,
            min=low,
            max=high,
        ),
        allow_paid_api_keys=SwitchChoice(
            value=mine.allow_paid_api_keys,
            server=settings.allow_paid_api_keys,
            mine="allow_paid_api_keys" in chosen,
        ),
        server_only=ServerOnly(
            backup_hour_utc=settings.backup_hour,
            workspace_task_ttl_days=settings.workspace_task_ttl_days,
            outreach_enabled=settings.outreach_enabled,
            memory_learn_enabled=settings.memory_learn_enabled,
        ),
    )


async def change(db: AsyncSession, user_id: uuid.UUID, changes: dict[str, Any]) -> None:
    """The owner's edit (validated by the schema; None = the server's value). Commits."""
    changes = dict(changes)
    if changes.get("allow_paid_api_keys") is True:
        changes["allow_paid_api_keys"] = None  # "on" is .env's value: the owner only tightens
    names = {v.strip() for k, v in changes.items() if k in MODEL_FIELDS and v is not None}
    if names - {""}:
        known = set(
            (
                await db.execute(
                    select(ModelConfig.model).where(
                        ModelConfig.user_id == user_id,
                        ModelConfig.enabled.is_(True),
                        ModelConfig.model.in_(names),
                    )
                )
            ).scalars()
        )
        if names - {""} - known:
            raise UnknownModel()
    for k in MODEL_FIELDS:
        if k in changes and changes[k] is not None:
            changes[k] = changes[k].strip() or None
    await update(db, user_id, changes)
    await AuditService(db).record(
        "owner_settings.updated",
        "success",
        actor_type="user",
        actor_id=user_id,
        user_id=user_id,
        details={"changed": changes},
    )
    await db.commit()
