"""Renewing an expiring «Войти через GitHub» sign-in, so the owner signs in once.

GitHub gives new OAuth Apps 8-hour access tokens and a 6-month refresh token. Each renewal
returns a new pair and the old refresh token stops working, so two renewals of the same token
would sign the owner out: one renewal runs at a time, under the integration row's lock, and
re-checks under that lock that it is still due.

The owner hears about it in the moloko chat: after each renewal (``GITHUB_RENEWAL_NOTICES=each``)
and when GitHub refuses one. The notice is a marker saved with the new tokens and sent in a
second transaction that clears it: a crash can neither lose the new tokens (GitHub has already
spent the old ones) nor send a notice twice. No model call.

It stops when the owner signs out (the refresh token is cleared with the token) or GitHub
refuses (status error); signing in again starts it afresh.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.crypto import DecryptionFailed, EncryptionUnavailable, secret_box
from app.events import bus
from app.integrations import github as gh
from app.integrations import github_oauth as oauth
from app.models.tooling import Integration
from app.outreach.alerts import owner_locale
from app.outreach.engine import post
from app.outreach.settings import get_settings, local_now
from app.services.audit import AuditService, Outcome
from app.services.github_login import store_token
from app.services.integrations import oauth_client_id

logger = logging.getLogger("moloko.github")

TEXTS = {
    "ru": {
        "renewed": "Доступ к GitHub продлён, действует до {until}.",
        "failed": "Не удалось продлить доступ к GitHub: {reason}. Войдите заново в "
        "«Настройки → Интеграции».",
        "time": "%d.%m.%Y %H:%M",
    },
    "en": {
        "renewed": "GitHub access renewed, valid until {until}.",
        "failed": "Could not renew GitHub access: {reason}. Sign in again in "
        "Settings → Integrations.",
        "time": "%Y-%m-%d %H:%M",
    },
}
REASONS = {
    "ru": {
        "bad_refresh_token": "GitHub больше не принимает вход (истёк или отозван)",
        "incorrect_client_credentials": "нет Client ID приложения OAuth",
    },
    "en": {
        "bad_refresh_token": "GitHub no longer accepts the sign-in (expired or revoked)",
        "incorrect_client_credentials": "the OAuth App's Client ID is missing",
    },
}


def _at(value: str) -> datetime:
    return datetime.fromisoformat(value)


async def _locked(db: AsyncSession, row_id: uuid.UUID) -> Integration | None:
    return (
        await db.execute(select(Integration).where(Integration.id == row_id).with_for_update())
    ).scalar_one_or_none()


async def renew_one(db: AsyncSession, settings: Settings, row_id: uuid.UUID, now: datetime) -> None:
    row = await _locked(db, row_id)
    refresh: dict[str, Any] = dict((row.config.get("refresh") or {}) if row else {})
    expires_at = row.config.get("expires_at") if row else None
    due = now + timedelta(seconds=settings.github_refresh_before_seconds)
    if row is None or not refresh or not expires_at or _at(expires_at) > due:
        await db.rollback()
        return
    client_id, _ = await oauth_client_id(db, settings, row.user_id)
    try:
        if not client_id:
            answer = oauth.TokenAnswer(error="incorrect_client_credentials")
        else:
            token = secret_box(settings).decrypt(refresh["token"])
            answer = await oauth.refresh_token(settings, client_id, token)
    except (EncryptionUnavailable, DecryptionFailed):
        answer = oauth.TokenAnswer(error="bad_refresh_token")
    except gh.GitHubError as exc:  # unreachable: try again next minute, say so once expired
        if _at(expires_at) <= now:
            row.status, row.last_error = "error", f"{exc} The sign-in expired; renewing it."
            await bus.commit(db)
        else:
            await db.rollback()
        return

    outcome: Outcome
    if answer.access_token:
        store_token(settings, row, answer, now)
        row.status, row.last_error = "ok", None
        notice = {"kind": "renewed"} if settings.github_renewal_notices == "each" else None
        outcome = "success"
    else:
        error = answer.error or "unknown"
        row.config = {**row.config, "refresh": None}
        row.status = "error"
        row.last_error = f"GitHub refused to renew the sign-in ({error[:60]}). Sign in again."
        notice = {"kind": "failed", "error": error[:60]}
        outcome = "failure"
    row.config = {**row.config, "renewal_notice": notice}
    await AuditService(db).record(
        "integration.updated",
        outcome,
        actor_type="system",
        user_id=row.user_id,
        resource_type="integration",
        resource_id="github",
        details={"changed": ["oauth_renewal"], "error": answer.error},
    )
    await bus.commit(db)


async def notify_one(db: AsyncSession, row_id: uuid.UUID) -> None:
    """The owner's one message about the last renewal, sent with the marker's removal."""
    row = await _locked(db, row_id)
    notice = (row.config.get("renewal_notice") or {}) if row else {}
    if row is None or not notice:
        await db.rollback()
        return
    locale = await owner_locale(db, row.user_id)
    texts = TEXTS[locale]
    if notice["kind"] == "renewed":
        expires_at = row.config.get("expires_at")
        s = await get_settings(db, row.user_id)
        until = local_now(s, _at(expires_at)).strftime(texts["time"]) if expires_at else "—"
        text = texts["renewed"].format(until=until)
    else:
        error = str(notice.get("error") or "")
        reason = REASONS[locale].get(error, f"GitHub: {error}")
        text = texts["failed"].format(reason=reason)
    await post(db, row.user_id, text, kind=f"github_{notice['kind']}", count=False)
    row.config = {**row.config, "renewal_notice": None}
    await bus.commit(db)


async def renew_due(
    sessionmaker: async_sessionmaker[AsyncSession], settings: Settings, now: datetime | None = None
) -> None:
    """The worker's tick: renew every expiring sign-in that is due, then send the notices."""
    now = now or datetime.now(UTC)
    async with sessionmaker() as db:
        ids = list(
            (
                await db.execute(
                    select(Integration.id).where(
                        Integration.kind == "github",
                        or_(
                            Integration.config["refresh"]["token"].astext.is_not(None),
                            Integration.config["renewal_notice"]["kind"].astext.is_not(None),
                        ),
                    )
                )
            ).scalars()
        )
    for row_id in ids:
        for step in ("renew", "notify"):
            async with sessionmaker() as db:
                try:
                    if step == "renew":
                        await renew_one(db, settings, row_id, now)
                    else:
                        await notify_one(db, row_id)
                except Exception:  # one broken row must not stop the others
                    logger.exception("github_renewal_failed", extra={"step": step})
