from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.tools.base import ToolCategory


class ToolOut(BaseModel):
    name: str
    title: str
    description: str
    group: str
    category: str
    source: Literal["builtin", "mcp"]
    server_id: uuid.UUID | None = None
    server_name: str | None = None
    enabled: bool
    available: bool
    input_schema: dict[str, Any]
    # Every agent may use it without allowing it (read-only history look-ups).
    always_allowed: bool = False


class ToolUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    category: ToolCategory | None = None  # MCP tools only: the owner classifies them


class ApprovalOut(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    agent_name: str | None
    task_id: uuid.UUID
    run_id: uuid.UUID
    tool_name: str
    category: str
    args: dict[str, Any]
    summary: str
    resources: list[str]
    consequences: str
    reason: str
    # Long strings in ``args`` are shortened; the whole arguments: GET /approvals/{id}/args.
    args_shortened: bool = False
    # What «Одобрить и больше не спрашивать» would cover for this agent: programs of a
    # command, a repository, a site, a colleague, or "" = the whole tool. None: not offered.
    always: list[str] | None = None
    status: str
    expires_at: datetime
    created_at: datetime | None
    resolved_at: datetime | None


class ApprovalArgsOut(BaseModel):
    """The exact arguments an approval is bound to (the card shows them shortened)."""

    args: dict[str, Any]


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Approve and don't ask again: the agent may do this kind of action from now on.
    always: bool = False


class ApproveAllIn(BaseModel):
    """«Одобрить всё»: the ids of the requests the owner saw (only those are approved)."""

    model_config = ConfigDict(extra="forbid")

    ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class ApproveAllOut(BaseModel):
    approved: int
    # Already answered, expired or not found: nothing to approve any more.
    skipped: int
    failed: int


class StandingApprovalOut(BaseModel):
    id: str
    tool: str
    scope: str  # "" = the whole tool
    since: str
    approval_id: str | None = None


class ToolCallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    agent_id: uuid.UUID
    step: int
    tool_name: str
    category: str | None
    args: dict[str, Any]
    decision: str | None
    decision_reason: str | None
    approval_id: uuid.UUID | None
    status: str
    result: str | None
    is_error: bool
    duration_ms: int | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class GitHubDeviceLoginOut(BaseModel):
    """«Войти через GitHub» in progress or just ended: the code the owner types on GitHub."""

    status: Literal["pending", "denied", "expired", "error"]
    user_code: str
    verification_uri: str
    expires_at: datetime
    error: str | None = None


class GitHubIntegrationOut(BaseModel):
    connected: bool
    enabled: bool
    token_hint: str | None
    login: str | None
    allowed_repos: list[str]
    status: str
    last_error: str | None
    last_checked_at: datetime | None
    auth_method: Literal["oauth", "token"] | None = None
    avatar_url: str | None = None
    # The OAuth App's Client ID (public, not a secret) and where it comes from.
    oauth_client_id: str | None = None
    oauth_client_id_source: Literal["env", "saved"] | None = None
    device: GitHubDeviceLoginOut | None = None
    # An expiring sign-in: when the token ends, and whether moloko renews it before then.
    expires_at: datetime | None = None
    auto_renew: bool = False


class GitHubOAuthClientUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: str = Field(max_length=64)  # "" removes the saved one

    @field_validator("client_id")
    @classmethod
    def _client_id(cls, value: str) -> str:
        value = value.strip()
        if value and not re.fullmatch(r"[A-Za-z0-9._-]{8,64}", value):
            raise ValueError("This does not look like a GitHub Client ID")
        return value


ALLOWED_REPOS_MAX = 100


class GitHubIntegrationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: SecretStr | None = Field(default=None, min_length=20, max_length=300)
    clear_token: bool = False
    enabled: bool | None = None
    allowed_repos: list[str] | None = Field(default=None, max_length=ALLOWED_REPOS_MAX)

    @field_validator("allowed_repos")
    @classmethod
    def _repos(cls, value: list[str] | None) -> list[str] | None:
        from app.integrations.github import REPO_RE

        if value is None:
            return None
        cleaned = [v.strip() for v in value if v.strip()]
        for repo in cleaned:
            if not REPO_RE.match(repo):
                raise ValueError(f"'{repo}' is not owner/name")
        return list(dict.fromkeys(cleaned))


class SandboxStatus(BaseModel):
    configured: bool
    ok: bool
    image: str | None
    limits: dict[str, Any]
    network: str
    allowed_commands: list[str]


class IntegrationsStatus(BaseModel):
    sandbox: SandboxStatus
    web_search: bool
    github: GitHubIntegrationOut


class McpServerOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    url: str
    has_token: bool
    enabled: bool
    status: str
    last_error: str | None
    last_checked_at: datetime | None
    server_info: dict[str, Any]
    headers: dict[str, Any] = Field(default_factory=dict)
    auth_source: str = "token"
    tools: list[ToolOut]


class McpServerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    url: str = Field(min_length=8, max_length=500, pattern=r"^https?://")
    token: SecretStr | None = Field(default=None, max_length=2000)


GITHUB_TOOLSETS = (
    "repos",
    "issues",
    "pull_requests",
    "actions",
    "code_security",
    "dependabot",
    "discussions",
    "gists",
    "git",
    "labels",
    "notifications",
    "orgs",
    "projects",
    "security_advisories",
    "stargazers",
    "users",
)


class GitHubMcpCreate(BaseModel):
    """Connect the official GitHub MCP server with the token saved in Integrations → GitHub."""

    model_config = ConfigDict(extra="forbid")

    readonly: bool = True
    toolsets: list[str] = Field(
        default_factory=lambda: ["repos", "issues", "pull_requests"], max_length=20
    )

    @field_validator("toolsets")
    @classmethod
    def _toolsets(cls, value: list[str]) -> list[str]:
        unknown = [t for t in value if t not in GITHUB_TOOLSETS]
        if unknown:
            raise ValueError(f"unknown toolsets: {unknown}")
        return list(dict.fromkeys(value)) or ["repos"]


class McpServerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=64)
    url: str | None = Field(default=None, min_length=8, max_length=500, pattern=r"^https?://")
    token: SecretStr | None = Field(default=None, max_length=2000)
    clear_token: bool = False
    enabled: bool | None = None


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    kind: str
    task_id: uuid.UUID | None
    created_at: datetime
    cleaned_at: datetime | None


class WorkspaceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)


class WorkspaceEntry(BaseModel):
    path: str
    type: Literal["file", "dir", "link"]
    size: int
    modified_at: datetime


class WorkspaceFileContent(BaseModel):
    path: str
    size: int
    content: str
    truncated: bool


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    actor_type: str
    actor_id: uuid.UUID | None
    action: str
    outcome: str
    resource_type: str | None
    resource_id: str | None
    details: dict[str, Any]


class AuditPage(BaseModel):
    items: list[AuditOut]
    next_cursor: str | None
