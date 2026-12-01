"""The weekly loop (Sprint 20): the owner's plan for a Monday-to-Sunday week — goal days,
focus topic or note, and when the review was saved.

Revision ID: 0030_weekly_plans
Revises: 0029_learning_retention
Create Date: 2026-12-01 07:42:07.451903+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030_weekly_plans"
down_revision: str | Sequence[str] | None = "0029_learning_retention"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "weekly_plans",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("goal_days", sa.Integer(), server_default="4", nullable=False),
        sa.Column("focus_topic_id", sa.Uuid(), nullable=True),
        sa.Column("focus_note", sa.String(length=280), server_default="", nullable=False),
        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["focus_topic_id"],
            ["learning_topics.id"],
            name=op.f("fk_weekly_plans_focus_topic_id_learning_topics"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_weekly_plans_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_weekly_plans")),
        sa.UniqueConstraint("user_id", "week_start", name="uq_weekly_plans_user_week"),
    )


def downgrade() -> None:
    op.drop_table("weekly_plans")
