"""GitHub connection settings and the status of tools' back-ends (sandbox, search)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.crypto import secret_box, secret_hint
from app.core.errors import AppError
from app.events import bus
from app.integrations import github as gh
from app.models.system import SystemSetting
from app.models.tooling import Integration
from app.sandbox.base import Sandbox
from app.schemas.tooling import (
    ALLOWED_REPOS_MAX,
    GitHubDeviceLoginOut,
    GitHubIntegrationOut,
    GitHubIntegrationUpdate,
    IntegrationsStatus,
    SandboxStatus,
)
from app.services.audit import AuditService

OAUTH_CLIENT_KEY = "github_oauth"  # system_settings: {"client_id": "..."}
AVATAR_PREFIX = "https://avatars.githubusercontent.com/"  # the only host the CSP lets in
# A pasted token, or none: nothing to renew (services/github_renewal.py).
NO_EXPIRY: dict[str, Any] = {"expires_at": None, "refresh": None, "renewal_notice": None}


async def oauth_client_id(
    db: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> tuple[str | None, str | None]:
    """The OAuth App's Client ID for «Войти через GitHub» and where it comes from: the
    environment wins over the one saved in Settings."""
    if settings.github_oauth_client_id.strip():
        return settings.github_oauth_client_id.strip(), "env"
    row = await _client_row(db, user_id)
    saved = str((row.value if row else {}).get("client_id") or "")
    return (saved, "saved") if saved else (None, None)


async def _client_row(db: AsyncSession, user_id: uuid.UUID) -> SystemSetting | None:
    return (
        await db.execute(
            select(SystemSetting).where(
                SystemSetting.user_id == user_id, SystemSetting.key == OAUTH_CLIENT_KEY
            )
        )
    ).scalar_one_or_none()


def _device_out(device: dict[str, Any] | None) -> GitHubDeviceLoginOut | None:
    if not device:
        return None
    return GitHubDeviceLoginOut(
        status=device["status"],
        user_code=device["user_code"],
        verification_uri=device["verification_uri"],
        expires_at=datetime.fromisoformat(device["expires_at"]),
        error=device.get("error"),
    )


def github_out(
    row: Integration | None, client: tuple[str | None, str | None] = (None, None)
) -> GitHubIntegrationOut:
    client_id, source = client
    if row is None:
        return GitHubIntegrationOut(
            connected=False,
            enabled=False,
            token_hint=None,
            login=None,
            allowed_repos=[],
            status="unknown",
            last_error=None,
            last_checked_at=None,
            oauth_client_id=client_id,
            oauth_client_id_source=source,
        )
    connected = bool(row.secret_encrypted)
    expires_at = row.config.get("expires_at")
    return GitHubIntegrationOut(
        connected=connected,
        enabled=row.enabled,
        token_hint=row.secret_hint,
        login=row.config.get("login"),
        allowed_repos=list(row.config.get("allowed_repos") or []),
        status=row.status,
        last_error=row.last_error,
        last_checked_at=row.last_checked_at,
        auth_method=(row.config.get("auth") or "token") if connected else None,
        avatar_url=row.config.get("avatar_url") if connected else None,
        oauth_client_id=client_id,
        oauth_client_id_source=source,
        device=_device_out(row.config.get("device")),
        expires_at=datetime.fromisoformat(expires_at) if connected and expires_at else None,
        auto_renew=connected and bool((row.config.get("refresh") or {}).get("token")),
    )


class IntegrationService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db, self.settings = db, settings

    async def github(self, user_id: uuid.UUID) -> GitHubIntegrationOut:
        return github_out(
            await gh.load_integration(self.db, user_id),
            await oauth_client_id(self.db, self.settings, user_id),
        )

    async def set_oauth_client_id(self, user_id: uuid.UUID, client_id: str) -> GitHubIntegrationOut:
        row = await _client_row(self.db, user_id)
        if row is None:
            row = SystemSetting(user_id=user_id, key=OAUTH_CLIENT_KEY, value={})
            self.db.add(row)
        row.value = {"client_id": client_id} if client_id else {}
        await AuditService(self.db).record(
            "integration.updated",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="integration",
            resource_id="github",
            details={"changed": ["oauth_client_id" if client_id else "oauth_client_id_cleared"]},
        )
        await bus.commit(self.db)
        return await self.github(user_id)

    async def update_github(
        self, user_id: uuid.UUID, data: GitHubIntegrationUpdate
    ) -> GitHubIntegrationOut:
        token = data.token.get_secret_value().strip() if data.token is not None else None
        user: dict[str, Any] | None = None
        if token is not None:
            # Ask GitHub before replacing anything: a browser that autofills a saved password
            # into the token field must not cost the owner a working sign-in.
            try:
                user = await gh.call(self.settings, token, "GET", "/user") or {}
            except gh.GitHubError as exc:
                raise AppError(str(exc), code="github_token_rejected", status_code=422) from exc
        row = await gh.load_integration(self.db, user_id)
        if row is None:
            row = Integration(
                user_id=user_id, kind="github", config={}, enabled=True, status="unknown"
            )
            self.db.add(row)
        changed: list[str] = []
        if data.clear_token and row.secret_encrypted:
            row.secret_encrypted = row.secret_hint = None
            row.config = {
                **row.config,
                "login": None,
                "auth": None,
                "avatar_url": None,
                **NO_EXPIRY,
            }
            row.status = "unknown"
            changed.append("token_cleared")
        if token is not None:
            row.secret_encrypted = secret_box(self.settings).encrypt(token)
            row.secret_hint = secret_hint(token)
            row.config = {**row.config, "auth": "token", "device": None, **NO_EXPIRY}
            changed.append("token")
        if data.enabled is not None and data.enabled != row.enabled:
            row.enabled = data.enabled
            changed.append("enabled")
        if data.allowed_repos is not None:
            row.config = {**row.config, "allowed_repos": data.allowed_repos}
            changed.append("allowed_repos")
        if user is not None:
            row.last_checked_at = datetime.now(UTC)
            self._checked(row, user)
        await AuditService(self.db).record(
            "integration.updated",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="integration",
            resource_id="github",
            details={"changed": changed},
        )
        await bus.commit(self.db)
        return await self.github(user_id)

    async def allow_created_repo(
        self, user_id: uuid.UUID, repo: str, agent_id: uuid.UUID | None
    ) -> bool:
        """A repository an agent just created joins the allow-list, if there is one — otherwise
        the agent could not push to it. False: no list (every repository is allowed already) or
        the list is full (the owner adds it in Settings)."""
        row = (
            await self.db.execute(
                select(Integration)
                .where(Integration.user_id == user_id, Integration.kind == "github")
                .with_for_update()
            )
        ).scalar_one_or_none()
        repos = list((row.config or {}).get("allowed_repos") or []) if row else []
        if row is None or not repos:
            return False
        if repo.lower() in {r.lower() for r in repos}:
            return True
        if len(repos) >= ALLOWED_REPOS_MAX:
            return False
        row.config = {**row.config, "allowed_repos": [*repos, repo]}
        await AuditService(self.db).record(
            "integration.updated",
            "success",
            actor_type="agent",
            actor_id=agent_id,
            user_id=user_id,
            resource_type="integration",
            resource_id="github",
            details={"changed": ["allowed_repos"], "added_repo": repo},
        )
        await bus.commit(self.db)
        return True

    async def test_github(self, user_id: uuid.UUID) -> GitHubIntegrationOut:
        row = await gh.load_integration(self.db, user_id)
        access = await gh.access_for(self.db, self.settings, user_id)
        if row is not None and access is not None:
            await self.check(row, access.token)
            await bus.commit(self.db)
        return await self.github(user_id)

    async def check(self, row: Integration, token: str) -> None:
        row.last_checked_at = datetime.now(UTC)
        try:
            user = await gh.call(self.settings, token, "GET", "/user") or {}
        except gh.GitHubError as exc:
            row.status, row.last_error = "error", str(exc)[:500]
            return
        self._checked(row, user)

    @staticmethod
    def _checked(row: Integration, user: dict[str, Any]) -> None:
        avatar = str(user.get("avatar_url") or "")
        row.status, row.last_error = "ok", None
        row.config = {
            **row.config,
            "login": str(user.get("login", "")),
            "avatar_url": avatar if avatar.startswith(AVATAR_PREFIX) else None,
        }

    async def status(self, user_id: uuid.UUID, sandbox: Sandbox | None) -> IntegrationsStatus:
        health: dict[str, object] = await sandbox.health() if sandbox is not None else {}
        limits = health.get("limits")
        return IntegrationsStatus(
            sandbox=SandboxStatus(
                configured=sandbox is not None,
                ok=bool(health.get("ok")),
                image=str(health["image"]) if health.get("image") else None,
                limits=limits if isinstance(limits, dict) else {},
                network=str(health.get("network") or "none"),
                allowed_commands=self.settings.sandbox_allowed_commands,
            ),
            web_search=bool(self.settings.searxng_url),
            github=await self.github(user_id),
        )
