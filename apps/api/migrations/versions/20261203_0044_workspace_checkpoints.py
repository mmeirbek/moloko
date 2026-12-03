"""Sprint 22: git checkpoints of workspaces, one per turn that changed files.

Revision ID: 0044_workspace_checkpoints
Revises: 0043_outbox
Create Date: 2026-12-04 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044_workspace_checkpoints"
down_revision: str | Sequence[str] | None = "0043_outbox"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_checkpoints",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=True),
        sa.Column("run_id", sa.Uuid(), nullable=True),
        sa.Column("turn_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("commit_sha", sa.String(length=64), nullable=False),
        sa.Column("parent_sha", sa.String(length=64), nullable=True),
        sa.Column("files_changed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("additions", sa.Integer(), server_default="0", nullable=False),
        sa.Column("deletions", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agent_runs.id"],
            name=op.f("fk_workspace_checkpoints_run_id_agent_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["turn_id"],
            ["agent_turns.id"],
            name=op.f("fk_workspace_checkpoints_turn_id_agent_turns"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_workspace_checkpoints_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_workspace_checkpoints_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspace_checkpoints")),
    )
    op.create_index(
        "ix_workspace_checkpoints_task", "workspace_checkpoints", ["task_id", "created_at"]
    )
    op.create_index(
        "ix_workspace_checkpoints_workspace",
        "workspace_checkpoints",
        ["workspace_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_workspace_checkpoints_workspace", table_name="workspace_checkpoints")
    op.drop_index("ix_workspace_checkpoints_task", table_name="workspace_checkpoints")
    op.drop_table("workspace_checkpoints")
