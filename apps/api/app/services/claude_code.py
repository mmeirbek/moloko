"""Claude Code with the owner's Claude subscription (issue #63): whether the sign-in in the
`claude-code` service works, a real check, and signing out. The sign-in itself happens in that
container with Anthropic's own flow; moloko never receives the credential."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.claude_code.client import ClaudeCodeClient, ClaudeCodeStatus
from app.core.config import Settings
from app.services.audit import AuditService

LOGIN_COMMAND = "docker compose exec claude-code claude auth login"


class ClaudeCodeService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.client = ClaudeCodeClient(settings)

    async def status(self) -> ClaudeCodeStatus:
        return await self.client.status()

    async def check(self, user_id: uuid.UUID) -> ClaudeCodeStatus:
        status = await self.client.check()
        await self._audit(user_id, "claude_code.checked", status)
        return status

    async def logout(self, user_id: uuid.UUID) -> ClaudeCodeStatus:
        status = await self.client.logout()
        await self._audit(user_id, "claude_code.signed_out", status)
        return status

    async def _audit(self, user_id: uuid.UUID, action: str, status: ClaudeCodeStatus) -> None:
        reached = status.state not in ("off", "unreachable")
        await AuditService(self.db).record(
            action,
            "success" if reached else "failure",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="claude_code",
            details={"state": status.state},
        )
        await self.db.commit()
