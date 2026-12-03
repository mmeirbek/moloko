"""Memory v3: what the chat changed in memory mid-answer (chat memory tools).

Revision ID: 0036_memory_ops
Revises: 0035_message_memory_used
Create Date: 2026-12-03 18:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036_memory_ops"
down_revision: str | Sequence[str] | None = "0035_message_memory_used"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "memory_ops",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("message_id", sa.Uuid(), nullable=True),
        sa.Column("op", sa.String(length=16), nullable=False),
        sa.Column("memory_id", sa.Uuid(), nullable=True),
        sa.Column("new_memory_id", sa.Uuid(), nullable=True),
        sa.Column("quote_hash", sa.String(length=64), nullable=False),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_memory_ops_user_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_memory_ops_conversation_id_conversations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_memory_ops_message_id_messages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["memory_id"],
            ["memories.id"],
            name=op.f("fk_memory_ops_memory_id_memories"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["new_memory_id"],
            ["memories.id"],
            name=op.f("fk_memory_ops_new_memory_id_memories"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_memory_ops")),
    )
    op.create_index("ix_memory_ops_message_id", "memory_ops", ["message_id"])
    op.create_index("ix_memory_ops_memory_id", "memory_ops", ["memory_id"])
    op.create_index("ix_memory_ops_new_memory_id", "memory_ops", ["new_memory_id"])


def downgrade() -> None:
    op.drop_index("ix_memory_ops_new_memory_id", table_name="memory_ops")
    op.drop_index("ix_memory_ops_memory_id", table_name="memory_ops")
    op.drop_index("ix_memory_ops_message_id", table_name="memory_ops")
    op.drop_table("memory_ops")
