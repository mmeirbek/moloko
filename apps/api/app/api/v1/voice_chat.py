"""Voice mode's own chat routes: get the voice model ready, and let moloko speak first."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Response

from app.api.deps import ChatStreamsDep, CurrentAuth, DbSession, GatewayDep, SettingsDep
from app.api.sse import queue_events, sse_event, sse_response
from app.api.v1.chats import SSE_DOC
from app.schemas.chat import MessageOut, SpeakFirstIn, VoiceWarmIn, VoiceWarmOut
from app.services import voice_chat
from app.services.chat import ChatService

router = APIRouter(prefix="/chats", tags=["chats"])


@router.post(
    "/{chat_id}/voice/warm",
    response_model=VoiceWarmOut,
    summary="Voice mode opened: get its model ready (Claude Code starts a process ahead)",
)
async def warm(
    chat_id: uuid.UUID,
    body: VoiceWarmIn,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
) -> VoiceWarmOut:
    conv = await ChatService(db, settings, gateway).get(ctx.user.id, chat_id)
    target = await voice_chat.target(db, gateway, settings, ctx.user.id, conv, body.model_config_id)
    return VoiceWarmOut(
        provider_kind=target.provider_kind, model=target.model, warmed=await gateway.warm(target)
    )


@router.post(
    "/{chat_id}/voice/speak-first",
    responses=SSE_DOC,
    summary="moloko speaks first: a greeting or a follow-up after a silence (streams it)",
)
async def speak_first(
    chat_id: uuid.UUID,
    body: SpeakFirstIn,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
    streams: ChatStreamsDep,
) -> Response:
    message = await voice_chat.speak_first(
        ChatService(db, settings, gateway),
        ctx.user.id,
        chat_id,
        body.kind,
        body.model_config_id,
        streams,
        emotion_tags=body.emotion_tags,
    )
    subscription = streams.subscribe(message.id)
    created = {
        "user_message": None,
        "assistant_message": MessageOut.model_validate(message).model_dump(mode="json"),
    }

    async def events() -> AsyncIterator[str]:
        yield sse_event("message.created", created)
        if subscription is None:
            return
        queue, missed = subscription
        try:
            if missed:
                yield sse_event("message.delta", {"message_id": str(message.id), "text": missed})
            async for frame in queue_events(queue):
                yield frame
        finally:
            streams.unsubscribe(message.id, queue)

    return sse_response(events())
