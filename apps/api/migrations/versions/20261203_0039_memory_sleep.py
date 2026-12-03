"""Memory v3: the nightly tidy-up — its runs, the patterns it proposes, and when each fact was
last shown to a chat answer (for staleness; filled from ``messages.memory_used``).

Revision ID: 0039_memory_sleep
Revises: 0036_memory_ops
Create Date: 2026-12-03 22:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0039_memory_sleep"
down_revision: str | Sequence[str] | None = "0036_memory_ops"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("memories", sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        """
        UPDATE memories m SET last_used_at = used.at
        FROM (
            SELECT (f->>'id')::uuid AS id, max(msg.created_at) AS at
            FROM messages msg, jsonb_array_elements(msg.memory_used->'facts') f
            WHERE msg.memory_used IS NOT NULL
              AND jsonb_typeof(msg.memory_used->'facts') = 'array'
            GROUP BY 1
        ) used
        WHERE m.id = used.id
        """
    )
    op.create_table(
        "memory_sleep_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("calls", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cost_usd", sa.Numeric(12, 6), server_default="0", nullable=False),
        sa.Column("merged", sa.Integer(), server_default="0", nullable=False),
        sa.Column("closed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("proposed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("stopped", sa.String(length=16), nullable=True),
        sa.Column("error", sa.String(length=64), nullable=True),
        sa.Column(
            "items",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_memory_sleep_runs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_memory_sleep_runs")),
    )
    op.create_index(
        "ix_memory_sleep_runs_user_started", "memory_sleep_runs", ["user_id", "started_at"]
    )
    op.create_table(
        "observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=10), server_default="proposed", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "kind IN ('pattern', 'mood', 'habit')", name=op.f("ck_observations_kind")
        ),
        sa.CheckConstraint(
            "status IN ('proposed', 'accepted', 'rejected')", name=op.f("ck_observations_status")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_observations_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["memory_sleep_runs.id"],
            name=op.f("fk_observations_run_id_memory_sleep_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_observations")),
    )
    op.create_index("ix_observations_user_status", "observations", ["user_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_observations_user_status", table_name="observations")
    op.drop_table("observations")
    op.drop_index("ix_memory_sleep_runs_user_started", table_name="memory_sleep_runs")
    op.drop_table("memory_sleep_runs")
    op.drop_column("memories", "last_used_at")
