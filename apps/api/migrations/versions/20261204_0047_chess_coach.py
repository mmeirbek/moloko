"""Chess teacher (#127): games with the teacher, lesson progress, the teacher's settings.

Revision ID: 0047_chess_coach
Revises: 0046_day_planner
Create Date: 2026-12-04 18:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0047_chess_coach"
down_revision: str | Sequence[str] | None = "0046_day_planner"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _base(table: str) -> list[sa.Column | sa.Constraint]:  # type: ignore[type-arg]
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f(f"fk_{table}_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
    ]


def upgrade() -> None:
    op.create_table(
        "chess_coach_sessions",
        *_base("chess_coach_sessions"),
        sa.Column("kind", sa.String(length=12), server_default="play", nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("my_color", sa.String(length=5), nullable=False),
        sa.Column("start_fen", sa.String(length=100), nullable=False),
        sa.Column("fen", sa.String(length=100), nullable=False),
        sa.Column("moves", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("position_eval", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(length=12), server_default="active", nullable=False),
        sa.Column("result", sa.String(length=8), nullable=True),
        sa.Column("hints", sa.Integer(), server_default="0", nullable=False),
        sa.Column("takebacks", sa.Integer(), server_default="0", nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_chess_coach_sessions_user_status", "chess_coach_sessions", ["user_id", "status"]
    )
    op.create_table(
        "chess_lesson_progress",
        *_base("chess_lesson_progress"),
        sa.Column("lesson_id", sa.String(length=64), nullable=False),
        sa.Column("step", sa.Integer(), server_default="0", nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "lesson_id", name="uq_chess_lesson_progress_user_lesson"),
    )
    op.create_table(
        "chess_coach_prefs",
        *_base("chess_coach_prefs"),
        sa.Column("level", sa.Integer(), server_default="3", nullable=False),
        sa.Column("remember", sa.Boolean(), server_default="true", nullable=False),
        sa.UniqueConstraint("user_id", name="uq_chess_coach_prefs_user_id"),
    )


def downgrade() -> None:
    op.drop_table("chess_coach_prefs")
    op.drop_table("chess_lesson_progress")
    op.drop_index("ix_chess_coach_sessions_user_status", table_name="chess_coach_sessions")
    op.drop_table("chess_coach_sessions")
