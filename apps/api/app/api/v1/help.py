"""«Как мне помогать»: 👍/👎 on answers and the help rules learned from them (memory v3)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.schemas.help import (
    FeedbackIn,
    FeedbackResult,
    HelpPreferenceCreate,
    HelpPreferenceOut,
    HelpPreferencesOut,
    HelpPreferenceUpdate,
)
from app.services.help import HelpService

router = APIRouter(tags=["memory"])


@router.put(
    "/messages/{message_id}/feedback",
    response_model=FeedbackResult,
    summary="👍/👎 on an answer, with reason chips and a note (replaces an earlier one)",
)
async def put_feedback(
    message_id: uuid.UUID, body: FeedbackIn, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> FeedbackResult:
    return await HelpService(db, settings).set_feedback(ctx.user.id, message_id, body)


@router.delete(
    "/messages/{message_id}/feedback",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Take a 👍/👎 back",
)
async def delete_feedback(
    message_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> Response:
    await HelpService(db, settings).clear_feedback(ctx.user.id, message_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/help-preferences", response_model=HelpPreferencesOut)
async def list_preferences(
    ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> HelpPreferencesOut:
    return await HelpService(db, settings).list_rules(ctx.user.id)


@router.post(
    "/help-preferences",
    response_model=HelpPreferenceOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add a rule in your own words (active at once)",
)
async def create_preference(
    body: HelpPreferenceCreate, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> HelpPreferenceOut:
    return await HelpService(db, settings).create(ctx.user.id, body)


@router.patch("/help-preferences/{pref_id}", response_model=HelpPreferenceOut)
async def update_preference(
    pref_id: uuid.UUID,
    body: HelpPreferenceUpdate,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> HelpPreferenceOut:
    return await HelpService(db, settings).update(ctx.user.id, pref_id, body)


@router.delete("/help-preferences/{pref_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_preference(
    pref_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> Response:
    await HelpService(db, settings).delete(ctx.user.id, pref_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/help-preferences/{pref_id}/accept",
    response_model=HelpPreferenceOut,
    summary="Accept a proposed rule",
)
async def accept_preference(
    pref_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> HelpPreferenceOut:
    return await HelpService(db, settings).decide(ctx.user.id, pref_id, accept=True)


@router.post(
    "/help-preferences/{pref_id}/reject",
    response_model=HelpPreferenceOut,
    summary="Reject a proposed rule (it is not proposed again)",
)
async def reject_preference(
    pref_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> HelpPreferenceOut:
    return await HelpService(db, settings).decide(ctx.user.id, pref_id, accept=False)
