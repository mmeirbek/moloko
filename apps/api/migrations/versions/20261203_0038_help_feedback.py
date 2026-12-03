"""Memory v3: 👍/👎 on answers and the rules «как мне помогать» learned from them.

The text moloko had written into an unlocked ``help_style`` profile block becomes one active
preference, because from now on that block is rendered from the preferences.

Revision ID: 0038_help_feedback
Revises: 0035_message_memory_used
Create Date: 2026-12-03 18:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0038_help_feedback"
down_revision: str | Sequence[str] | None = "0035_message_memory_used"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _times() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "message_feedback",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column(
            "reasons", postgresql.ARRAY(sa.String(length=16)), server_default="{}", nullable=False
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("scope", sa.String(length=32), server_default="all", nullable=False),
        *_times(),
        sa.CheckConstraint("rating IN (-1, 1)", name=op.f("ck_message_feedback_rating")),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_message_feedback_message_id_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_message_feedback_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_message_feedback")),
        sa.UniqueConstraint("message_id", name=op.f("uq_message_feedback_message_id")),
    )
    op.create_index(
        "ix_message_feedback_user_created", "message_feedback", ["user_id", "created_at"]
    )
    op.create_table(
        "help_preferences",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("scope", sa.String(length=32), server_default="all", nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("evidence", sa.Integer(), server_default="1", nullable=False),
        sa.Column("signal", sa.String(length=32), nullable=True),
        sa.Column("source_message_id", sa.Uuid(), nullable=True),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        *_times(),
        sa.ForeignKeyConstraint(
            ["source_message_id"],
            ["messages.id"],
            name=op.f("fk_help_preferences_source_message_id_messages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_help_preferences_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_help_preferences")),
    )
    op.create_index("ix_help_preferences_user_status", "help_preferences", ["user_id", "status"])
    op.execute(
        """
        INSERT INTO help_preferences (id, user_id, text, scope, source, status, evidence)
        SELECT gen_random_uuid(), user_id, btrim(content), 'all',
               CASE WHEN updated_by = 'user' THEN 'owner' ELSE 'sleep' END, 'active', 1
        FROM profile_blocks
        WHERE key = 'help_style' AND NOT locked AND btrim(content) <> ''
        """
    )


def downgrade() -> None:
    op.drop_index("ix_help_preferences_user_status", table_name="help_preferences")
    op.drop_table("help_preferences")
    op.drop_index("ix_message_feedback_user_created", table_name="message_feedback")
    op.drop_table("message_feedback")
