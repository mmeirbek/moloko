from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.claude_code.client import ClaudeCodeStatus
from app.services.claude_code import LOGIN_COMMAND, ClaudeCodeService

router = APIRouter(prefix="/claude-code", tags=["models"])


class ClaudeCodeStatusOut(BaseModel):
    """Claude Code with the owner's Claude subscription (service `claude-code`). The sign-in
    stays in that container; this only says whether it works."""

    state: Literal["off", "unreachable", "not_signed_in", "signed_in", "expired", "error"] = (
        Field(description="off = CLAUDE_CODE_URL is empty; expired = Anthropic refused the sign-in")
    )
    method: str | None = Field(description="How the CLI is signed in (its own word)")
    version: str
    expires_at: str | None
    checked_at: datetime | None = Field(description="The last real check or failed run")
    error: str | None
    login_command: str = Field(description="What the owner runs on the server to sign in")


def _out(s: ClaudeCodeStatus) -> ClaudeCodeStatusOut:
    return ClaudeCodeStatusOut(
        state=s.state,
        method=s.method,
        version=s.version,
        expires_at=s.expires_at,
        checked_at=s.checked_at,
        error=s.error,
        login_command=LOGIN_COMMAND,
    )


@router.get(
    "/status",
    response_model=ClaudeCodeStatusOut,
    summary="Whether Claude Code is signed in with the owner's Claude plan on the server",
)
async def claude_code_status(
    ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ClaudeCodeStatusOut:
    return _out(await ClaudeCodeService(db, settings).status())


@router.post(
    "/check",
    response_model=ClaudeCodeStatusOut,
    summary="Check the sign-in with one tiny real request through the owner's plan",
)
async def claude_code_check(
    ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ClaudeCodeStatusOut:
    return _out(await ClaudeCodeService(db, settings).check(ctx.user.id))


@router.post(
    "/logout",
    response_model=ClaudeCodeStatusOut,
    summary="Sign Claude Code out on the server (claude auth logout)",
)
async def claude_code_logout(
    ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ClaudeCodeStatusOut:
    return _out(await ClaudeCodeService(db, settings).logout(ctx.user.id))
