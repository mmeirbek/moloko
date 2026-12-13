# ruff: noqa: RUF001 — the owner reads Russian here (mixed with Latin names)
"""Telegram replies: the owner writes to their bot, moloko answers in the "moloko" chat and in
Telegram.

The answer is a web chat answer (``ChatService.send``): the same row lock and busy check, the
same prompt, memory tools, learning, summary and failure handling. So Telegram and the web
never answer one chat at the same time on different histories: while the web is writing an
answer, a Telegram message stays in Telegram (its update is not confirmed) and is taken on a
later poll; while Telegram is answering, a web message waits in line as usual.

Voice messages are transcribed like the web's voice input (``ai_services.transcribe``).
Photos are not read yet: the worker has no access to chat attachments, so moloko says so.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import uuid
from datetime import UTC, datetime
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.events import bus
from app.models.chat import Message
from app.models.tooling import Integration
from app.outreach import telegram
from app.outreach.engine import TELEGRAM_KIND, _secrets, add_message, moloko_chat
from app.outreach.settings import (
    get_settings,
    get_state,
    note_telegram_conflict,
    save_settings,
    save_state,
)
from app.providers.base import ProviderError
from app.providers.gateway import ModelGateway
from app.schemas.chat import MessageOut
from app.services.chat_stream import ChatStreamManager

logger = logging.getLogger("moloko.outreach")

TELEGRAM_FILE_MAX = 20_000_000  # the Bot API serves files up to 20 MB
PHOTO_TEXT = (
    "📷 Фото из Telegram я пока не умею смотреть. Отправьте его в веб-чате moloko — "
    "там я его увижу.\n\nI can't see photos from Telegram yet; send it in the moloko web chat."
)


class _Defer:
    """The chat is busy with a web answer: take this update on a later poll."""


DEFER: Final = _Defer()
_polling = asyncio.Lock()  # one poll at a time: a long answer must not be handled twice


def telegram_error_text(exc: AppError) -> str:
    """What the owner reads in Telegram when moloko cannot answer (Russian first: the owner's
    language; English after it)."""
    d = exc.details or {}
    if exc.code == "budget_exceeded":
        resets = str(d.get("resets_at", ""))[:10]
        return (
            f"⚠️ Месячный лимит расходов исчерпан: ${d.get('spent_usd')} из ${d.get('limit_usd')}. "
            f"Он обновится {resets}. Поднять лимит: moloko → Настройки → Расходы.\n\n"
            f"Monthly cost limit reached: ${d.get('spent_usd')} of ${d.get('limit_usd')}; "
            f"renews {resets}."
        )
    if exc.code == "model_unpriced":
        return (
            "⚠️ У выбранной модели нет цены, а лимит включён — moloko её не вызывает. Выберите "
            "другую модель или укажите цену в Настройки → AI.\n\n" + exc.message
        )
    return f"⚠️ {exc.message}"


def failed_text(reason: str) -> str:
    """The answer failed (provider error, interrupted, empty answer): say so honestly."""
    return (
        f"⚠️ Не получилось ответить: {reason}\n"
        "Ваше сообщение сохранено в чате «moloko» — напишите ещё раз чуть позже.\n\n"
        f"Could not answer: {reason}"
    )


def new_link_code() -> str:
    return f"{secrets.randbelow(900_000) + 100_000}"


async def _store_refused(
    sessionmaker: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    text: str,
    exc: AppError,
) -> None:
    """No answer could start (no model, budget): keep the owner's message and the reason in
    the chat, as the web does for a message from the line."""
    from app.models.chat import Conversation

    async with sessionmaker() as db:
        conv = await db.get(Conversation, conversation_id)
        if conv is None:
            return
        await add_message(db, conv, "user", text)
        now = datetime.now(UTC)
        failed = Message(
            conversation_id=conversation_id,
            user_id=user_id,
            role="assistant",
            content="",
            status="failed",
            error_code=exc.code,
            error_message=exc.message,
            created_at=now,
            completed_at=now,
        )
        db.add(failed)
        await db.flush()
        await bus.emit(
            db,
            user_id=user_id,
            type="chat.message_completed",
            payload={
                "conversation_id": str(conversation_id),
                "message": MessageOut.model_validate(failed).model_dump(mode="json"),
            },
        )
        await bus.commit(db)


async def answer_from_telegram(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: ModelGateway,
    settings: Settings,
    streams: ChatStreamManager,
    user_id: uuid.UUID,
    text: str,
) -> str | None:
    """The owner wrote in Telegram: the message goes into the moloko chat and gets a chat
    answer. Returns what to send back (the answer, or why there is none). Raises
    ``GenerationInProgress`` while another answer is being written in that chat."""
    from app.services.chat import ChatService, GenerationInProgress

    async with sessionmaker() as db:
        state = await get_state(db, user_id, lock=True)
        conv = await moloko_chat(db, user_id, state)
        await save_state(db, user_id, state)
        await db.commit()
        conversation_id = conv.id
    async with sessionmaker() as db:
        try:
            owner, answer, stream = await ChatService(db, settings, gateway).send(
                user_id, conversation_id, text, None, streams, wait_in_line=False, cite=False
            )
        except GenerationInProgress:
            raise
        except AppError as exc:
            await db.rollback()
            await _store_refused(sessionmaker, user_id, conversation_id, text, exc)
            return telegram_error_text(exc)
        # An open web chat shows the owner's message now; the answer brings its own event.
        await bus.emit(
            db,
            user_id=user_id,
            type="chat.message_completed",
            payload={
                "conversation_id": str(conversation_id),
                "message": MessageOut.model_validate(owner).model_dump(mode="json"),
            },
        )
        await bus.commit(db)
    assert answer is not None and stream is not None and stream.task is not None
    await stream.task  # it saves the answer or the failure itself (chat_stream._run)
    async with sessionmaker() as db:
        saved = await db.get(Message, answer.id)
    if saved is None:  # the owner deleted the chat meanwhile
        return None
    if saved.status == "completed":
        return saved.content
    return failed_text(saved.error_message or saved.error_code or "unknown error")


async def _heard(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: ModelGateway,
    settings: Settings,
    token: str,
    user_id: uuid.UUID,
    update: telegram.Update,
) -> tuple[str, str | None]:
    """(what the voice message says, or "" and what to reply instead)."""
    from app.services import ai_services
    from app.services.stt import LocalStt

    limit = min(settings.voice_upload_max_bytes, TELEGRAM_FILE_MAX)
    if update.file_id is None or (update.file_size or 0) > limit:
        return "", "⚠️ Голосовое слишком длинное — запишите покороче.\n\nThe voice note is too long."
    try:
        audio = await telegram.download(token, update.file_id, limit)
        async with sessionmaker() as db:
            text = await ai_services.transcribe(
                db,
                gateway,
                settings,
                LocalStt(settings),
                user_id,
                audio,
                "voice.ogg",
                "audio/ogg",
                None,
            )
    except telegram.TelegramError:
        return "", failed_text("Telegram did not give the voice message")
    except AppError as exc:
        return "", telegram_error_text(exc)
    except ProviderError as exc:
        return "", failed_text(exc.message)
    if not text.strip():
        return "", "⚠️ В голосовом ничего не расслышал.\n\nI could not hear anything in it."
    return text.strip(), None


async def _handle_update(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: ModelGateway,
    settings: Settings,
    streams: ChatStreamManager,
    token: str,
    user_id: uuid.UUID,
    update: telegram.Update,
) -> str | _Defer | None:
    from app.services.chat import GenerationInProgress

    async with sessionmaker() as db:
        state = await get_state(db, user_id, lock=True)
        offset = state.telegram_offset
        state.telegram_offset = max(offset, update.update_id + 1)
        link = (
            await db.execute(
                select(Integration)
                .where(Integration.user_id == user_id, Integration.kind == TELEGRAM_KIND)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if link is None:
            await save_state(db, user_id, state)
            await db.commit()
            return None
        linked = link.config.get("chat_id")
        text = update.text.strip()
        if linked is None:
            # Linking: "/start <code>" with the code shown in Settings, from any chat, once.
            code = state.telegram_link_code
            ok = bool(code) and text in (f"/start {code}", code)
            if ok:
                link.config = {**link.config, "chat_id": update.chat_id}
                link.status = "ok"
                state.telegram_link_code = None
                # Linking asks for Telegram: moloko's own messages go there too from now on
                # (the owner can switch that off in Settings).
                chosen = await get_settings(db, user_id)
                chosen.telegram = True
                await save_settings(db, user_id, chosen)
            await save_state(db, user_id, state)
            await db.commit()
            return "moloko 🐄 ✓" if ok else None
        await save_state(db, user_id, state)
        await db.commit()
    if int(linked) != update.chat_id:
        return None  # only the owner's linked chat is served
    if update.kind == "photo":
        return PHOTO_TEXT
    if update.kind == "voice":
        text, reply = await _heard(sessionmaker, gateway, settings, token, user_id, update)
        if reply is not None:
            return reply
    if not text or text.startswith("/start"):
        return None
    try:
        return await answer_from_telegram(sessionmaker, gateway, settings, streams, user_id, text)
    except GenerationInProgress:
        async with sessionmaker() as db:  # not taken: Telegram gives it again next time
            state = await get_state(db, user_id, lock=True)
            if state.telegram_offset == update.update_id + 1:
                state.telegram_offset = max(offset, update.update_id)
                await save_state(db, user_id, state)
                await db.commit()
        return DEFER


async def _conflict(sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID) -> None:
    """getUpdates said 409: another program reads this bot. Settings shows it; the log says it
    once per streak instead of on every poll."""
    async with sessionmaker() as db:
        state = await get_state(db, user_id, lock=True)
        if note_telegram_conflict(state, datetime.now(UTC)):
            logger.warning("telegram_bot_read_elsewhere", extra={"user_id": str(user_id)})
        await save_state(db, user_id, state)
        await db.commit()


async def poll_telegram(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: ModelGateway,
    settings: Settings,
    streams: ChatStreamManager,
) -> int:
    """Worker, every few seconds: new Telegram messages of every owner with a bot."""
    if _polling.locked():
        return 0
    async with _polling:
        async with sessionmaker() as db:
            rows = list(
                (
                    await db.execute(
                        select(Integration).where(
                            Integration.kind == TELEGRAM_KIND, Integration.enabled.is_(True)
                        )
                    )
                ).scalars()
            )
            links = [
                (r.user_id, _secrets(settings).decrypt(r.secret_encrypted))
                for r in rows
                if r.secret_encrypted
            ]
        handled = 0
        for user_id, token in links:
            async with sessionmaker() as db:
                state = await get_state(db, user_id)
            try:
                updates = await telegram.get_updates(token, state.telegram_offset)
            except telegram.TelegramError as exc:
                if exc.code == 409:
                    await _conflict(sessionmaker, user_id)
                else:
                    logger.info("telegram_poll_failed", extra={"error": str(exc)[:100]})
                continue
            for update in updates:
                try:
                    reply = await _handle_update(
                        sessionmaker, gateway, settings, streams, token, user_id, update
                    )
                except Exception as exc:  # noqa: BLE001 — the rest of the batch still counts
                    logger.warning("telegram_update_failed", extra={"error": type(exc).__name__})
                    reply = failed_text("something went wrong on the server")
                if isinstance(reply, _Defer):
                    break  # later updates wait too: their order is kept
                if reply:
                    try:
                        await telegram.send_message(token, update.chat_id, reply)
                    except telegram.TelegramError as exc:
                        logger.warning("telegram_send_failed", extra={"error": str(exc)[:100]})
                handled += 1
        return handled
