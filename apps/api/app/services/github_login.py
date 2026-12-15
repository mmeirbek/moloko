"""«Войти через GitHub» (OAuth device flow): the owner asks for a code here, types it on
github.com, and the worker polls GitHub until the sign-in is approved, refused or expired.

The flow's state lives in the GitHub integration row (``config["device"]``), so a page
reload, another device or a worker restart all see the same thing. The device code is
encrypted like the token; the user code is shown to the owner and is not a secret on its own.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.crypto import DecryptionFailed, EncryptionUnavailable, secret_box, secret_hint
from app.core.errors import AppError
from app.events import bus
from app.integrations import github as gh
from app.integrations import github_oauth as oauth
from app.models.tooling import Integration
from app.schemas.tooling import GitHubIntegrationOut
from app.services.audit import AuditService
from app.services.integrations import IntegrationService, oauth_client_id

logger = logging.getLogger("moloko.github")


class GitHubLoginUnavailable(AppError):
    status_code = 409
    code = "github_oauth_not_configured"
    message = "Paste the Client ID of your GitHub OAuth App first."


class GitHubLoginFailed(AppError):
    status_code = 502
    code = "github_login_failed"


class GitHubLoginService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db, self.settings = db, settings
        self.integrations = IntegrationService(db, settings)

    async def start(self, user_id: uuid.UUID) -> GitHubIntegrationOut:
        client_id, _ = await oauth_client_id(self.db, self.settings, user_id)
        if not client_id:
            raise GitHubLoginUnavailable()
        try:
            code = await oauth.request_device_code(self.settings, client_id)
        except gh.GitHubError as exc:
            raise GitHubLoginFailed(str(exc)) from None
        row = await gh.load_integration(self.db, user_id)
        if row is None:
            row = Integration(
                user_id=user_id, kind="github", config={}, enabled=True, status="unknown"
            )
            self.db.add(row)
        now = datetime.now(UTC)
        row.config = {
            **row.config,
            "device": {
                "id": uuid.uuid4().hex,
                "status": "pending",
                "user_code": code.user_code,
                "verification_uri": code.verification_uri,
                "device_code": secret_box(self.settings).encrypt(code.device_code),
                "interval": code.interval,
                "expires_at": (now + timedelta(seconds=code.expires_in)).isoformat(),
                "next_poll_at": (now + timedelta(seconds=code.interval)).isoformat(),
            },
        }
        await bus.commit(self.db)
        return await self.integrations.github(user_id)

    async def cancel(self, user_id: uuid.UUID) -> GitHubIntegrationOut:
        row = await gh.load_integration(self.db, user_id)
        if row is not None and row.config.get("device"):
            row.config = {**row.config, "device": None}
            await bus.commit(self.db)
        return await self.integrations.github(user_id)


def _at(value: str) -> datetime:
    return datetime.fromisoformat(value)


async def _locked(db: AsyncSession, row_id: uuid.UUID) -> Integration | None:
    return (
        await db.execute(select(Integration).where(Integration.id == row_id).with_for_update())
    ).scalar_one_or_none()


async def poll_one(db: AsyncSession, settings: Settings, row: Integration, now: datetime) -> None:
    """One step of one pending sign-in: at most one request to GitHub, never before the
    interval GitHub asked for."""
    row_id, user_id = row.id, row.user_id
    device: dict[str, Any] = dict(row.config.get("device") or {})
    if device.get("status") != "pending" or now < _at(device["next_poll_at"]):
        return
    client_id, _ = await oauth_client_id(db, settings, user_id)
    if now >= _at(device["expires_at"]):
        answer = oauth.TokenAnswer(error="expired_token")
    elif not client_id:
        answer = oauth.TokenAnswer(error="incorrect_client_credentials")
    else:
        try:
            device_code = secret_box(settings).decrypt(device["device_code"])
            answer = await oauth.poll_token(settings, client_id, device_code)
        except (EncryptionUnavailable, DecryptionFailed):
            answer = oauth.TokenAnswer(error="incorrect_device_code")
        except gh.GitHubError:  # GitHub unreachable: try again after the interval
            answer = oauth.TokenAnswer(error="authorization_pending")
    await db.rollback()  # end the read; the row is re-read under a lock below

    locked = await _locked(db, row_id)
    current = dict((locked.config.get("device") or {}) if locked else {})
    if locked is None or current.get("id") != device["id"] or current.get("status") != "pending":
        await db.rollback()  # cancelled or restarted while GitHub was answering
        return
    interval = int(current["interval"])
    if answer.access_token:
        await _signed_in(db, settings, locked, answer, now)
        return
    if answer.error in ("authorization_pending", "slow_down"):
        if answer.error == "slow_down":
            interval = max(answer.interval or 0, interval + oauth.SLOW_DOWN_STEP)
        current.update(
            interval=interval, next_poll_at=(now + timedelta(seconds=interval)).isoformat()
        )
    elif answer.error == "expired_token":
        current.update(status="expired", device_code=None)
    elif answer.error == "access_denied":
        current.update(status="denied", device_code=None)
    else:
        current.update(status="error", device_code=None, error=oauth.error_text(answer.error or ""))
    locked.config = {**locked.config, "device": current}
    await bus.commit(db)


def store_token(
    settings: Settings, row: Integration, answer: oauth.TokenAnswer, now: datetime
) -> None:
    """Keep a token GitHub just issued. An expiring one also keeps when it expires and its
    refresh token (encrypted like the token), which the worker uses to renew it
    (services/github_renewal.py); a token without ``expires_in`` lives until revoked."""
    box = secret_box(settings)
    token = answer.access_token or ""
    row.secret_encrypted = box.encrypt(token)
    row.secret_hint = secret_hint(token)
    expires_at = (now + timedelta(seconds=answer.expires_in)) if answer.expires_in else None
    refresh = None
    if expires_at and answer.refresh_token:
        lives = answer.refresh_token_expires_in
        refresh = {
            "token": box.encrypt(answer.refresh_token),
            "expires_at": (now + timedelta(seconds=lives)).isoformat() if lives else None,
        }
    row.config = {
        **row.config,
        "expires_at": expires_at.isoformat() if expires_at else None,
        "refresh": refresh,
    }


async def _signed_in(
    db: AsyncSession,
    settings: Settings,
    row: Integration,
    answer: oauth.TokenAnswer,
    now: datetime,
) -> None:
    store_token(settings, row, answer, now)
    token = answer.access_token or ""
    row.enabled = True
    row.config = {
        **row.config,
        "auth": "oauth",
        "scopes": answer.scope,
        "device": None,
        "renewal_notice": None,
    }
    await IntegrationService(db, settings).check(row, token)
    await AuditService(db).record(
        "integration.updated",
        "success",
        actor_type="user",
        actor_id=row.user_id,
        user_id=row.user_id,
        resource_type="integration",
        resource_id="github",
        details={"changed": ["oauth_login"], "scopes": answer.scope},
    )
    await bus.commit(db)


async def poll_due(
    sessionmaker: async_sessionmaker[AsyncSession], settings: Settings, now: datetime | None = None
) -> int:
    """The worker's tick: advance every pending sign-in that is due. Returns how many."""
    now = now or datetime.now(UTC)
    async with sessionmaker() as db:
        rows = (
            (
                await db.execute(
                    select(Integration).where(
                        Integration.kind == "github",
                        Integration.config["device"]["status"].astext == "pending",
                    )
                )
            )
            .scalars()
            .all()
        )
        ids = [r.id for r in rows]
    done = 0
    for row_id in ids:
        async with sessionmaker() as db:
            row = await db.get(Integration, row_id)
            if row is None:
                continue
            try:
                await poll_one(db, settings, row, now)
                done += 1
            except Exception:  # one broken row must not stop the others
                logger.exception("github_login_poll_failed")
    return done
