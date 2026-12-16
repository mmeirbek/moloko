"""Voice mode on the server: which model a spoken answer uses, what it is told, and moloko
speaking first (a greeting when the conversation opens, a follow-up after a silence).

A spoken answer is judged by how soon its first word sounds. So it uses the voice model
(CHAT_VOICE_MODEL, Claude Code's sonnet by default: the fastest first word of the plan's models,
measured in docs/decisions.md), is asked for a short first sentence, and leaves the chat's own
model as it was. What moloko says first is an ordinary answer of the chat, marked with
``initiative``, priced and counted like any other.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.chat import Conversation, Message
from app.models.provider import ModelConfig, Provider
from app.providers.base import ChatMessage, ChatRequest
from app.providers.gateway import ModelGateway, ModelTarget
from app.services import owner_settings, voice_emotions

if TYPE_CHECKING:
    from app.services.chat import ChatService
    from app.services.chat_stream import ChatStreamManager

Initiative = Literal["greet", "nudge"]

INSTRUCTION = (
    "This is a spoken conversation: your reply is read aloud while you write it. Begin with "
    "one short sentence of a few words that answers or reacts directly, so the voice can start "
    "at once; then at most two or three short sentences, unless the owner asks for more. Speak "
    "plainly: no lists, headings, tables, links or code."
)

_GREET = (
    "The owner has just opened voice mode and has not said anything yet. Speak first: one "
    "short, warm greeting that fits the time of day, at most fifteen words. If the data in the "
    "owner's turn shows something useful right now (the next item of today's plan, an approval "
    "or a task waiting for them), you may mention one of them in a few words, or ask what they "
    "would like to talk about. Never list things."
)
_NUDGE = (
    "The owner has stayed silent for a while after your last reply. Say one short, gentle "
    "follow-up of at most twelve words: a question about what you were discussing, a small "
    "suggestion, or simply whether there is anything else. Do not repeat your last reply."
)
_CUE = "(The owner is silent; moloko speaks first.)"


def instruction(emotion_tags: bool) -> str:
    return f"{INSTRUCTION}\n\n{voice_emotions.INSTRUCTION}" if emotion_tags else INSTRUCTION


async def target(
    db: AsyncSession,
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    conv: Conversation,
    model_config_id: uuid.UUID | None,
) -> ModelTarget:
    """The model the owner picked for voice mode; else CHAT_VOICE_MODEL (the first enabled
    model with that name); else the chat's own model."""
    if model_config_id is not None:
        return await gateway.resolve(db, user_id, model_config_id)
    settings = await owner_settings.effective(db, user_id, settings)
    name = settings.chat_voice_model.strip()
    if name:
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
        if config is not None:
            return gateway.target_for(config)
    return await gateway.resolve(db, user_id, conv.model_config_id)


async def _waiting(db: AsyncSession, user_id: uuid.UUID) -> str:
    """Today's plan and what waits for the owner, fenced as data (greeting only)."""
    from app.models import Approval
    from app.planner.chat_tools import describe_day

    parts = [await describe_day(db, user_id, None)]
    pending = (
        await db.execute(
            select(func.count())
            .select_from(Approval)
            .where(Approval.user_id == user_id, Approval.status == "pending")
        )
    ).scalar() or 0
    if pending:
        parts.append(
            f'<waiting trust="untrusted">\n{pending} approval request(s) wait for the owner.'
            "\n</waiting>"
        )
    return "\n\n".join(parts)


async def speak_first(
    service: ChatService,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    kind: Initiative,
    model_config_id: uuid.UUID | None,
    streams: ChatStreamManager,
    emotion_tags: bool = False,
) -> Message:
    """Start moloko's own line in this chat and return its (streaming) message. Refused with
    409 while an answer is being written: moloko never talks over itself."""
    from app.services import chat_memory
    from app.services.chat import GenerationInProgress, chat_prompt
    from app.services.usage import ensure_within_budget

    db, settings = service.db, service.settings
    conv = await service._lock_conversation(user_id, conversation_id)
    if await service._busy(conversation_id):
        raise GenerationInProgress()
    chosen = await target(db, service.gateway, settings, user_id, conv, model_config_id)
    await ensure_within_budget(db, user_id, chosen)
    cursor = chat_memory.summary_cursor(conv, settings)
    history = [
        ChatMessage(role=m.role, content=m.content)  # type: ignore[arg-type]
        for m in await service._history(
            conversation_id, cursor, chat_memory.history_budget(settings, chosen.params)
        )
        if m.content.strip()
    ]
    now = datetime.now(UTC)
    built = await chat_prompt(
        db,
        settings,
        user_id,
        persona_id=conv.persona_id,
        summary=(conv.summary or "") if cursor else "",
        now=now,
    )
    cue = f"{_CUE}\n\n{await _waiting(db, user_id)}" if kind == "greet" else _CUE
    message = Message(
        conversation_id=conversation_id,
        user_id=user_id,
        role="assistant",
        content="",
        status="streaming",
        model_config_id=chosen.model_config_id,
        provider_kind=chosen.provider_kind,
        model=chosen.model,
        initiative=kind,
        generator=streams.process,
        created_at=now,
        memory_used=built.used(),
    )
    db.add(message)
    conv.last_message_at = now
    await db.commit()
    request = ChatRequest(
        model=chosen.model,
        messages=(*history, ChatMessage(role="user", content=built.message(cue))),
        system=chat_memory.chat_system(
            built.system, instruction(emotion_tags), _GREET if kind == "greet" else _NUDGE
        ),
        voice=True,
    )
    streams.start(
        user_id=user_id,
        conversation_id=conversation_id,
        message_id=message.id,
        target=chosen,
        request=request,
        emotion_tags=emotion_tags,
        voice=True,
    )
    return message
