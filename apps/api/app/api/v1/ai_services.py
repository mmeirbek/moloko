from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentAuth, DbSession, GatewayDep, SettingsDep
from app.core.config import Settings
from app.providers.gateway import ModelGateway
from app.schemas.ai_services import AiServicesIn, AiServicesOut
from app.services import ai_services
from app.services import embed as local_embed
from app.services.audit import AuditService

router = APIRouter(prefix="/ai", tags=["search"])


async def _out(
    db: AsyncSession, gateway: ModelGateway, settings: Settings, user_id: uuid.UUID
) -> AiServicesOut:
    chosen = await ai_services.load_settings(db, user_id)
    try:
        target = await ai_services.resolve(db, gateway, settings, user_id)
    except ai_services.AiServiceUnavailable:
        target = None
    embed_status = await local_embed.status(settings)
    search_engine: Literal["local", "provider"] | None
    if embed_status == "ready":
        search_engine, search_model = "local", settings.embed_model
    elif target is not None:
        search_engine, search_model = "provider", target.embedding_model
    else:
        search_engine, search_model = None, None
    return AiServicesOut(
        provider_id=chosen.get("provider_id"),
        active_provider_id=target.provider_id if target else None,
        active_provider_name=target.name if target else None,
        available=target is not None,
        search_engine=search_engine,
        search_model=search_model,
        local_embed_status=embed_status,
        local_embed_model=settings.embed_model if local_embed.configured(settings) else None,
        embedding_model=chosen.get("embedding_model") or settings.embedding_model,
        embedding_dimensions=int(
            chosen.get("embedding_dimensions") or settings.embedding_dimensions
        ),
        semantic_search=bool(chosen.get("semantic_search", True)),
    )


@router.get("/settings", response_model=AiServicesOut, summary="Semantic search")
async def get_settings(
    ctx: CurrentAuth, db: DbSession, gateway: GatewayDep, settings: SettingsDep
) -> AiServicesOut:
    return await _out(db, gateway, settings, ctx.user.id)


@router.put("/settings", response_model=AiServicesOut)
async def put_settings(
    body: AiServicesIn,
    ctx: CurrentAuth,
    db: DbSession,
    gateway: GatewayDep,
    settings: SettingsDep,
) -> AiServicesOut:
    value = body.model_dump(mode="json", exclude_none=True)
    value.setdefault("semantic_search", body.semantic_search)
    await ai_services.save_settings(db, ctx.user.id, value)
    await AuditService(db).record(
        "ai_services.updated",
        "success",
        actor_type="user",
        actor_id=ctx.user.id,
        user_id=ctx.user.id,
        resource_type="ai_services",
        details={k: v for k, v in value.items() if k != "provider_id"},
    )
    await db.commit()
    return await _out(db, gateway, settings, ctx.user.id)
