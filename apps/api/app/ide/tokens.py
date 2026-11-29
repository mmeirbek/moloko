"""Personal access tokens (Sprint 17): ``mlk_`` + 43 random characters, shown once; only the
SHA-256 is stored. Used by the IDE bridge (MCP) and hooks with ``Authorization: Bearer``."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotAuthenticated
from app.models.ide import AccessToken
from app.models.user import User

PREFIX = "mlk_"
TOUCH_EVERY = timedelta(minutes=5)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return PREFIX + secrets.token_urlsafe(32)


async def create_token(db: AsyncSession, user_id: uuid.UUID, name: str) -> tuple[AccessToken, str]:
    token = new_token()
    row = AccessToken(
        user_id=user_id, name=name.strip()[:100], prefix=token[:8], token_hash=digest(token)
    )
    db.add(row)
    await db.flush()
    return row, token


async def user_for_token(db: AsyncSession, authorization: str | None) -> User:
    """The token's owner; NotAuthenticated for a missing, unknown or revoked token."""
    if not authorization or not authorization.startswith("Bearer "):
        raise NotAuthenticated()
    token = authorization.removeprefix("Bearer ").strip()
    if not token.startswith(PREFIX):
        raise NotAuthenticated()
    row = (
        await db.execute(select(AccessToken).where(AccessToken.token_hash == digest(token)))
    ).scalar_one_or_none()
    if row is None or row.revoked_at is not None:
        raise NotAuthenticated()
    user = await db.get(User, row.user_id)
    if user is None:
        raise NotAuthenticated()
    now = datetime.now(UTC)
    if row.last_used_at is None or now - row.last_used_at > TOUCH_EVERY:
        row.last_used_at = now
        await db.commit()
    return user
