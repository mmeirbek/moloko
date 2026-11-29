"""Sprint 18: the owner's switch for approving coding plans before any code."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.orchestrator.plan_approval import gate_enabled, set_gate

router = APIRouter(prefix="/coding", tags=["agents"])


class SpecGateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class SpecGateOut(BaseModel):
    enabled: bool
    available: bool


@router.get("/spec-gate", response_model=SpecGateOut)
async def get_gate(ctx: CurrentAuth, db: DbSession, settings: SettingsDep) -> SpecGateOut:
    return SpecGateOut(
        enabled=await gate_enabled(db, ctx.user.id, settings),
        available=settings.coding_spec_gate,
    )


@router.put("/spec-gate", response_model=SpecGateOut)
async def put_gate(
    body: SpecGateIn, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> SpecGateOut:
    await set_gate(db, ctx.user.id, body.enabled)
    await db.commit()
    return await get_gate(ctx, db, settings)
