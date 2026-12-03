from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKey


class WorkspaceCheckpoint(UUIDPrimaryKey, Base):
    """A git snapshot of a workspace (sprint 22): taken after a turn that changed files, so
    each turn's changes can be read and the workspace put back to any checkpoint. The commit
    lives in the workspace's shadow git directory (app/workspaces/checkpoints.py)."""

    __tablename__ = "workspace_checkpoints"
    __table_args__ = (
        Index("ix_workspace_checkpoints_task", "task_id", "created_at"),
        Index("ix_workspace_checkpoints_workspace", "workspace_id", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    task_id: Mapped[uuid.UUID | None]
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="SET NULL")
    )
    turn_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_turns.id", ondelete="SET NULL")
    )
    # start (before the run's first turn) | turn | before_revert | revert
    kind: Mapped[str] = mapped_column(String(16))
    commit_sha: Mapped[str] = mapped_column(String(64))
    parent_sha: Mapped[str | None] = mapped_column(String(64))
    files_changed: Mapped[int] = mapped_column(Integer, server_default="0")
    additions: Mapped[int] = mapped_column(Integer, server_default="0")
    deletions: Mapped[int] = mapped_column(Integer, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
