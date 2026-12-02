from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import CurrentAuth, SettingsDep
from app.claude_code.client import ClaudeCodeClient

router = APIRouter(prefix="/claude-code", tags=["models"])

LOGIN_COMMAND = "docker compose exec -it claude-code claude auth login"


class ClaudeCodeStatusOut(BaseModel):
    """Claude Code with the owner's own Claude subscription (service `claude-code`)."""

    configured: bool = Field(description="CLAUDE_CODE_URL is set (the service is part of moloko)")
    reachable: bool
    logged_in: bool
    mode: str | None = Field(description='"subscription" or "api_key" — how it is signed in')
    version: str
    expires_at: str | None = Field(None, description="When the sign-in ends (ISO time)")
    login_command: str = Field(description="What the owner runs on the server to sign in")


@router.get(
    "/status",
    response_model=ClaudeCodeStatusOut,
    summary="Whether Claude Code is signed in with the owner's subscription on the server",
)
async def claude_code_status(ctx: CurrentAuth, settings: SettingsDep) -> ClaudeCodeStatusOut:
    s = await ClaudeCodeClient(settings).status()
    return ClaudeCodeStatusOut(
        configured=s.configured,
        reachable=s.reachable,
        logged_in=s.logged_in,
        mode=s.mode,
        version=s.version,
        expires_at=s.expires_at,
        login_command=LOGIN_COMMAND,
    )
