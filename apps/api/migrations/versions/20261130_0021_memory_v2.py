"""Memory v2 (Sprint 11): facts valid in time, facts learned automatically.

* ``memories.valid_from`` / ``valid_to`` — a fact that stopped being true is closed, not
  deleted; existing rows: valid from their creation, still current.
* ``memories.superseded_by`` — the fact that replaced it.
* ``memories.source_message_id`` — the owner's message a learned fact came from.
* ``conversations.learn_memory`` — learning on/off per chat (default on).

Revision ID: 0021_memory_v2
Revises: 0020_usage_cache_tokens
Create Date: 2026-11-30 15:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021_memory_v2"
down_revision: str | Sequence[str] | None = "0020_usage_cache_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "memories",
        sa.Column(
            "valid_from", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.execute("UPDATE memories SET valid_from = created_at")
    op.add_column("memories", sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True))
    op.add_column("memories", sa.Column("superseded_by", sa.Uuid(), nullable=True))
    op.add_column("memories", sa.Column("source_message_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_memories_superseded_by_memories"),
        "memories",
        "memories",
        ["superseded_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_memories_source_message_id_messages"),
        "memories",
        "messages",
        ["source_message_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "conversations",
        sa.Column("learn_memory", sa.Boolean(), server_default="true", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("conversations", "learn_memory")
    op.drop_constraint(
        op.f("fk_memories_source_message_id_messages"), "memories", type_="foreignkey"
    )
    op.drop_constraint(op.f("fk_memories_superseded_by_memories"), "memories", type_="foreignkey")
    op.drop_column("memories", "source_message_id")
    op.drop_column("memories", "superseded_by")
    op.drop_column("memories", "valid_to")
    op.drop_column("memories", "valid_from")
