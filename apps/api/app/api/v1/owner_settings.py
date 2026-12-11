"""Settings → Background work: the owner's own values for switches that otherwise live in .env."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.schemas.owner_settings import OwnerSettingsIn, OwnerSettingsOut
from app.services import owner_settings

router = APIRouter(prefix="/owner-settings", tags=["system"])


@router.get(
    "",
    response_model=OwnerSettingsOut,
    summary="Background models and switches: the value in use, the server's and whose it is",
)
async def get_owner_settings(
    ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> OwnerSettingsOut:
    return owner_settings.overview(settings, await owner_settings.load(db, ctx.user.id))


@router.patch("", response_model=OwnerSettingsOut, summary="Change some (null = the server's)")
async def patch_owner_settings(
    body: OwnerSettingsIn, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> OwnerSettingsOut:
    await owner_settings.change(db, ctx.user.id, body.model_dump(exclude_unset=True))
    return await get_owner_settings(ctx, db, settings)
