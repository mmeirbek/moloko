"""«Что я использовал» under an answer: what it was shown from memory, and undoing the memory
changes it made (memory v3)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.schemas.memories import AnswerUndoOut, MemoryUsedItemsOut
from app.services.memories import MemoryService
from app.services.memory_used import used_items

router = APIRouter(prefix="/messages", tags=["memory"])


@router.get(
    "/{message_id}/memory-used",
    response_model=MemoryUsedItemsOut,
    summary="The facts, episodes and help rules an answer used, as they are now",
)
async def get_memory_used(
    message_id: uuid.UUID, ctx: CurrentAuth, db: DbSession
) -> MemoryUsedItemsOut:
    return await used_items(db, ctx.user.id, message_id)


@router.post(
    "/{message_id}/memory-undo",
    response_model=AnswerUndoOut,
    summary="Undo every memory change the chat made in this answer (all or none)",
)
async def undo_answer_memory(
    message_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> AnswerUndoOut:
    count = await MemoryService(db, settings).undo_answer(ctx.user.id, message_id)
    return AnswerUndoOut(undone=count)
