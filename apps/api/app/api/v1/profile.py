"""The owner's profile (Sprint 12): read, edit, lock, history, restore, rewrite now."""

from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.core.errors import NotFound
from app.memory.profile import (
    BLOCKS,
    consolidate,
    ensure_blocks,
    last_consolidated_at,
    spec,
    sync_help_style,
    write_block,
)
from app.models.profile import ProfileBlock, ProfileBlockRevision
from app.schemas.profile import (
    ProfileBlockOut,
    ProfileBlockUpdate,
    ProfileOut,
    ProfileRestore,
    ProfileRevisionOut,
)
from app.services import owner_settings
from app.services.audit import AuditService

router = APIRouter(prefix="/profile", tags=["memory"])


def _out(block: ProfileBlock) -> ProfileBlockOut:
    return ProfileBlockOut(
        key=block.key,
        label=spec(block.key).label,
        content=block.content,
        locked=block.locked,
        revision=block.revision,
        updated_by=block.updated_by,
        updated_at=block.updated_at,
    )


@router.get("", response_model=ProfileOut)
async def get_profile(ctx: CurrentAuth, db: DbSession, settings: SettingsDep) -> ProfileOut:
    blocks = await ensure_blocks(db, ctx.user.id)
    await db.commit()
    return ProfileOut(
        enabled=(await owner_settings.effective(db, ctx.user.id, settings)).profile_enabled,
        max_chars=settings.profile_block_max_chars,
        blocks=[_out(blocks[b.key]) for b in BLOCKS],
        last_consolidated_at=await last_consolidated_at(db, ctx.user.id),
    )


@router.patch("/{key}", response_model=ProfileBlockOut, summary="Edit or lock one block")
async def update_block(
    key: str, body: ProfileBlockUpdate, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ProfileBlockOut:
    spec(key)
    blocks = await ensure_blocks(db, ctx.user.id, for_update=True)
    block = blocks[key]
    changed: list[str] = []
    if body.content is not None and write_block(
        db, block, body.content, by="user", settings=settings
    ):
        changed.append("content")
    locked = body.locked
    if key == "help_style" and "content" in changed and locked is None:
        # Unlocked, this block is rendered from the help rules: the owner's own text would be
        # overwritten by the next rule change, so writing it locks it.
        locked = True
    if locked is not None and locked != block.locked:
        block.locked = locked
        changed.append("locked")
        if key == "help_style" and not locked:  # back to the rules
            await sync_help_style(db, ctx.user.id, settings)
    if changed:
        await AuditService(db).record(
            "profile.updated",
            "success",
            actor_type="user",
            actor_id=ctx.user.id,
            user_id=ctx.user.id,
            resource_type="profile",
            resource_id=key,
            details={"changed": changed},
        )
    await db.commit()
    return _out(block)


@router.get("/{key}/revisions", response_model=list[ProfileRevisionOut])
async def block_revisions(key: str, ctx: CurrentAuth, db: DbSession) -> list[ProfileRevisionOut]:
    spec(key)
    blocks = await ensure_blocks(db, ctx.user.id)
    await db.commit()
    rows = await db.execute(
        select(ProfileBlockRevision)
        .where(ProfileBlockRevision.block_id == blocks[key].id)
        .order_by(ProfileBlockRevision.revision.desc())
    )
    return [ProfileRevisionOut.model_validate(r) for r in rows.scalars()]


@router.post("/{key}/restore", response_model=ProfileBlockOut, summary="Bring back a revision")
async def restore_block(
    key: str, body: ProfileRestore, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ProfileBlockOut:
    spec(key)
    blocks = await ensure_blocks(db, ctx.user.id, for_update=True)
    old = (
        await db.execute(
            select(ProfileBlockRevision).where(
                ProfileBlockRevision.block_id == blocks[key].id,
                ProfileBlockRevision.revision == body.revision,
            )
        )
    ).scalar_one_or_none()
    if old is None:
        raise NotFound("No such version.")
    write_block(db, blocks[key], old.content, by="user", settings=settings)
    await db.commit()
    return _out(blocks[key])


@router.post("/rewrite", response_model=ProfileOut, summary="moloko rewrites it from facts now")
async def rewrite_now(
    request: Request, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ProfileOut:
    await consolidate(
        request.app.state.db.sessionmaker, request.app.state.gateway, settings, ctx.user.id
    )
    return await get_profile(ctx, db, settings)
