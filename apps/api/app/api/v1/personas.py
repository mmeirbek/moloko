"""Roles moloko can take in chats (Sprint 13)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status
from sqlalchemy import update

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.core.errors import AppError
from app.models.chat import Conversation
from app.personas.service import (
    _check,
    create_persona,
    ensure_personas,
    get_persona,
    reset_builtin,
    set_default,
)
from app.schemas.personas import PersonaCreate, PersonaOut, PersonaUpdate

router = APIRouter(prefix="/personas", tags=["chat"])


class BuiltinPersonaKept(AppError):
    status_code = 409
    code = "persona_builtin"
    message = "moloko's own roles cannot be deleted; reset or edit them instead."


@router.get("", response_model=list[PersonaOut])
async def list_personas(ctx: CurrentAuth, db: DbSession) -> list[PersonaOut]:
    rows = await ensure_personas(db, ctx.user.id)
    await db.commit()
    return [PersonaOut.model_validate(p) for p in rows]


@router.post("", response_model=PersonaOut, status_code=status.HTTP_201_CREATED)
async def add_persona(
    body: PersonaCreate, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> PersonaOut:
    p = await create_persona(
        db,
        ctx.user.id,
        name=body.name,
        instructions=body.instructions,
        emoji=body.emoji,
        summary=body.summary,
        max_chars=settings.persona_max_chars,
    )
    await db.commit()
    return PersonaOut.model_validate(p)


@router.patch("/{persona_id}", response_model=PersonaOut)
async def edit_persona(
    persona_id: uuid.UUID,
    body: PersonaUpdate,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> PersonaOut:
    p = await get_persona(db, ctx.user.id, persona_id)
    _check(body.name, body.instructions, settings.persona_max_chars)
    if body.name is not None:
        p.name = body.name.strip()
    if body.emoji is not None:
        p.emoji = body.emoji.strip()
    if body.summary is not None:
        p.summary = body.summary.strip()
    if body.instructions is not None:
        p.instructions = body.instructions.strip()
    if body.voice is not None:
        p.voice = body.voice.strip()
    if body.is_default is True:
        await set_default(db, ctx.user.id, p)
    elif body.is_default is False and p.is_default:
        await set_default(db, ctx.user.id, None)
    await db.commit()
    await db.refresh(p)
    return PersonaOut.model_validate(p)


@router.post("/{persona_id}/reset", response_model=PersonaOut, summary="Bring moloko's text back")
async def reset_persona(persona_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> PersonaOut:
    p = await get_persona(db, ctx.user.id, persona_id)
    reset_builtin(p)
    await db.commit()
    await db.refresh(p)
    return PersonaOut.model_validate(p)


@router.delete("/{persona_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_persona(persona_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> Response:
    p = await get_persona(db, ctx.user.id, persona_id)
    if p.builtin:
        raise BuiltinPersonaKept()
    await db.execute(
        update(Conversation).where(Conversation.persona_id == p.id).values(persona_id=None)
    )
    await db.delete(p)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
