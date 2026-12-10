"""moloko writes first (Sprint 14): settings, "check now", morning digest now, Telegram."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.core.config import Settings
from app.core.errors import AppError
from app.models.tooling import Integration
from app.outreach import telegram
from app.outreach.engine import TELEGRAM_KIND, _secrets, digest, heartbeat
from app.outreach.settings import (
    OutreachSettings,
    get_settings,
    get_state,
    save_settings,
    save_state,
    sent_today,
    telegram_conflict,
)
from app.outreach.telegram_chat import new_link_code
from app.schemas.outreach import (
    OutreachOut,
    OutreachRunOut,
    TelegramConnect,
    TelegramStatus,
)
from app.services.audit import AuditService

router = APIRouter(prefix="/outreach", tags=["notifications"])


class TelegramTokenInvalid(AppError):
    status_code = 422
    code = "telegram_token_invalid"
    message = "Telegram did not accept this bot token. Copy it again from @BotFather."


class OutreachOff(AppError):
    status_code = 409
    code = "outreach_off"
    message = "moloko writing first is switched off on this server (OUTREACH_ENABLED)."


async def _link(db: AsyncSession, user_id: object) -> Integration | None:
    return (
        await db.execute(
            select(Integration).where(
                Integration.user_id == user_id, Integration.kind == TELEGRAM_KIND
            )
        )
    ).scalar_one_or_none()


async def _out(db: AsyncSession, user_id: object, settings: Settings) -> OutreachOut:
    s = await get_settings(db, user_id)  # type: ignore[arg-type]
    state = await get_state(db, user_id)  # type: ignore[arg-type]
    link = await _link(db, user_id)
    return OutreachOut(
        available=settings.outreach_enabled,
        settings=s,
        sent_today=sent_today(s, state, datetime.now(UTC)),
        last_check_at=state.last_check_at,
        conversation_id=state.conversation_id,
        telegram=TelegramStatus(
            connected=link is not None and bool(link.secret_encrypted),
            bot=(link.config or {}).get("bot") if link else None,
            linked=bool(link and (link.config or {}).get("chat_id")),
            link_code=state.telegram_link_code if link else None,
            token_hint=link.secret_hint if link else None,
            conflict=link is not None and telegram_conflict(state, datetime.now(UTC)),
        ),
    )


@router.get("", response_model=OutreachOut)
async def get_outreach(ctx: CurrentAuth, db: DbSession, settings: SettingsDep) -> OutreachOut:
    return await _out(db, ctx.user.id, settings)


@router.put("/settings", response_model=OutreachOut)
async def put_settings(
    body: OutreachSettings, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> OutreachOut:
    await save_settings(db, ctx.user.id, body)
    await db.commit()
    return await _out(db, ctx.user.id, settings)


@router.post("/check-now", response_model=OutreachRunOut, summary="Run one heartbeat now")
async def check_now(request: Request, ctx: CurrentAuth, settings: SettingsDep) -> OutreachRunOut:
    if not settings.outreach_enabled:
        raise OutreachOff()
    message = await heartbeat(
        request.app.state.db.sessionmaker,
        request.app.state.gateway,
        settings,
        ctx.user.id,
        force=True,
    )
    return OutreachRunOut(sent=message is not None, message=message)


@router.post("/digest-now", response_model=OutreachRunOut, summary="Write the digest now")
async def digest_now(request: Request, ctx: CurrentAuth, settings: SettingsDep) -> OutreachRunOut:
    if not settings.outreach_enabled:
        raise OutreachOff()
    text = await digest(
        request.app.state.db.sessionmaker,
        request.app.state.gateway,
        settings,
        ctx.user.id,
        force=True,
    )
    return OutreachRunOut(sent=text is not None, message=text)


@router.put("/telegram", response_model=OutreachOut, summary="Connect your Telegram bot")
async def connect_telegram(
    body: TelegramConnect, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> OutreachOut:
    token = body.token.strip()
    try:
        bot = await telegram.get_me(token)
    except telegram.TelegramError:
        raise TelegramTokenInvalid() from None
    link = await _link(db, ctx.user.id)
    if link is None:
        link = Integration(user_id=ctx.user.id, kind=TELEGRAM_KIND)
        db.add(link)
    # A new token for the same bot (issued in @BotFather to lock out another reader) keeps
    # the linked chat; another bot is linked again.
    kept = (link.config or {}).get("chat_id") if (link.config or {}).get("bot") == bot else None
    link.secret_encrypted = _secrets(settings).encrypt(token)
    link.secret_hint = "…" + token[-4:]
    link.config = {"bot": bot, "chat_id": kept}
    link.enabled = True
    link.status = "ok" if kept else "linking"
    state = await get_state(db, ctx.user.id, lock=True)
    state.telegram_link_code = None if kept else new_link_code()
    state.telegram_offset = 0
    state.telegram_conflicts, state.telegram_conflict_at = 0, None
    await save_state(db, ctx.user.id, state)
    await AuditService(db).record(
        "integration.connected",
        "success",
        actor_type="user",
        actor_id=ctx.user.id,
        user_id=ctx.user.id,
        resource_type="integration",
        resource_id=TELEGRAM_KIND,
    )
    await db.commit()
    return await _out(db, ctx.user.id, settings)


@router.delete("/telegram", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect_telegram(ctx: CurrentAuth, db: DbSession) -> Response:
    link = await _link(db, ctx.user.id)
    if link is not None:
        await db.delete(link)
        await AuditService(db).record(
            "integration.disconnected",
            "success",
            actor_type="user",
            actor_id=ctx.user.id,
            user_id=ctx.user.id,
            resource_type="integration",
            resource_id=TELEGRAM_KIND,
        )
        await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
