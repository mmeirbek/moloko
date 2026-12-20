from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class Agent(UUIDPrimaryKey, Timestamps, Base):
    """An agent of the owner (spec 8.3). The owner has two: Claude Code and Codex
    (``runtime`` = ``claude_code`` / ``codex``, owner's decision 2026-12-20). Archived rows are
    the agents of before (the Orchestrator, the owner's own agents): kept so old tasks show
    who did them."""

    __tablename__ = "agents"
    __table_args__ = (
        Index("ix_agents_user_type", "user_id", "agent_type"),
        Index(
            "uq_agents_cli",
            "user_id",
            "runtime",
            unique=True,
            postgresql_where=text("archived_at IS NULL AND runtime IN ('claude_code', 'codex')"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, server_default="")
    agent_type: Mapped[str] = mapped_column(String(16))
    specialization: Mapped[str | None] = mapped_column(String(64))
    # provider + model are chosen through a model config (spec: model per agent).
    model_config_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("model_configs.id", ondelete="SET NULL")
    )
    system_prompt: Mapped[str] = mapped_column(Text, server_default="")
    autonomy_level: Mapped[str] = mapped_column(String(16), server_default="supervised")
    allowed_tools: Mapped[list[str]] = mapped_column(server_default=text("'[]'::jsonb"))
    permissions: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    status: Mapped[str] = mapped_column(String(16), server_default="idle")
    paused_from: Mapped[str | None] = mapped_column(String(16))
    current_task_id: Mapped[uuid.UUID | None]
    parent_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agents.id", ondelete="SET NULL")
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(index=True)  # subagents: the run they serve
    depth: Mapped[int] = mapped_column(Integer, server_default="0")
    limits: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    memory_settings: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    # Which agent CLI this agent is: claude_code | codex ("native" / "orchestrator" on old rows).
    runtime: Mapped[str] = mapped_column(String(32), server_default="native")
    # A project workspace shared by this agent's tasks; NULL = a new workspace per task.
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workspaces.id", ondelete="SET NULL")
    )
    config_version: Mapped[int] = mapped_column(Integer, server_default="1")
    archived_at: Mapped[datetime | None]
    # «Полный доступ»: since when this agent may use every enabled, available tool without
    # approvals (merges and github_api changes still ask). The Claude Code and Codex agents get
    # it when they are made: an agent CLI only works with it (tools/policy.check_cli_model).
    full_access_since: Mapped[datetime | None]

    @property
    def full_access(self) -> bool:
        """Only a persistent autonomous agent can have it (never subagents/the Orchestrator)."""
        return self.full_access_since is not None and self.agent_type == "autonomous"


class AgentRun(UUIDPrimaryKey, Timestamps, Base):
    """One execution of an agent for a goal. ``state`` is the resumable checkpoint."""

    __tablename__ = "agent_runs"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    agent_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[uuid.UUID] = mapped_column(index=True)
    parent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(20))
    phase: Mapped[str | None] = mapped_column(String(20))
    plan: Mapped[dict[str, Any] | None]
    state: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    steps: Mapped[int] = mapped_column(Integer, server_default="0")
    usage: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    result: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(500))
    error_id: Mapped[str | None] = mapped_column(String(64))
    conversation_id: Mapped[uuid.UUID | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class AgentTurn(UUIDPrimaryKey, Timestamps, Base):
    """One turn of a run (the run is the thread, sprint 22): one model call of moloko's own
    loop (``kind=model``) or one turn of an agent CLI (``kind=cli``: Codex / Claude Code, its
    commands and file edits in ``items``). Opened before the call, closed in the same
    transaction as the run's checkpoint, so the two never disagree."""

    __tablename__ = "agent_turns"
    __table_args__ = (
        UniqueConstraint("run_id", "ordinal"),
        Index("ix_agent_turns_task", "task_id", "ordinal"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agent_runs.id", ondelete="CASCADE"))
    task_id: Mapped[uuid.UUID]
    ordinal: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(8))  # model | cli
    # running | completed | failed | interrupted
    status: Mapped[str] = mapped_column(String(16))
    step: Mapped[int | None] = mapped_column(Integer)  # the run step it produced (tool_calls.step)
    # What was new for this turn (excerpts): the task, tool results, the owner's notes.
    input: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    output: Mapped[str] = mapped_column(Text, server_default="")
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    model: Mapped[str | None] = mapped_column(String(200))
    usage: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    error_code: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
