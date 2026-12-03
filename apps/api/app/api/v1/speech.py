"""Reading answers aloud (Sprint 15)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentAuth, DbSession, GatewayDep, SettingsDep
from app.core.errors import AppError, NotFound
from app.models.chat import Conversation, Message
from app.models.persona import Persona
from app.services.tts import language_of, speak, speakable

router = APIRouter(prefix="/voice", tags=["voice"])


class SpeakIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: uuid.UUID | None = Field(default=None, description="Read this chat message")
    text: str | None = Field(default=None, max_length=20_000, description="…or this text")
    chat_id: uuid.UUID | None = Field(
        default=None, description="With `text`: speak it in this chat's role voice (voice mode)"
    )


class SpeakNeedsInput(AppError):
    status_code = 422
    code = "speak_needs_input"
    message = "Say which message or text to read aloud."


async def _role_voice(
    db: AsyncSession, user_id: uuid.UUID, chat_id: uuid.UUID | None
) -> tuple[str | None, str | None]:
    """The voice and speaking manner of the chat's role (none: the default voice)."""
    if chat_id is None:
        return None, None
    conv = await db.get(Conversation, chat_id)
    if conv is None or conv.user_id != user_id:
        raise NotFound("Chat not found.")
    persona = await db.get(Persona, conv.persona_id) if conv.persona_id else None
    if persona is None:
        return None, None
    manner = f"Speak as {persona.name}: {persona.summary}" if persona.summary else None
    return persona.voice or None, manner


@router.post(
    "/speak",
    summary="Text to speech: MP3 (409 tts_unavailable = use the device's voice)",
    responses={200: {"content": {"audio/mpeg": {}}}},
)
async def speak_endpoint(
    body: SpeakIn, ctx: CurrentAuth, db: DbSession, gateway: GatewayDep, settings: SettingsDep
) -> Response:
    chat_id = body.chat_id
    if body.message_id is not None:
        msg = await db.get(Message, body.message_id)
        if msg is None or msg.user_id != ctx.user.id:
            raise NotFound("Message not found.")
        text = msg.content
        chat_id = msg.conversation_id
    elif body.text:
        text = body.text
    else:
        raise SpeakNeedsInput()
    voice, manner = await _role_voice(db, ctx.user.id, chat_id)
    speech = await speak(db, gateway, settings, ctx.user.id, text, voice=voice, manner=manner)
    clean = speakable(text, settings.tts_max_chars)
    return Response(
        content=speech.audio,
        media_type=speech.media_type,
        headers={
            "X-Voice-Engine": speech.engine,
            "X-Voice-Language": language_of(clean),
            "Cache-Control": "no-store",
        },
    )
