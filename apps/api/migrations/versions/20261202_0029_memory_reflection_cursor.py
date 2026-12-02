"""Where moloko's background reflection on a chat stopped (memory/learn.py).

Revision ID: 0029_memory_reflection_cursor
Revises: 0028_usage_cost_basis
Create Date: 2026-12-02 08:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029_memory_reflection_cursor"
down_revision: str | Sequence[str] | None = "0028_usage_cost_basis"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("memory_learned_upto_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Chats that already exist start from now: old messages were learned one by one before.
    op.execute("UPDATE conversations SET memory_learned_upto_at = now() WHERE learn_memory IS TRUE")


def downgrade() -> None:
    op.drop_column("conversations", "memory_learned_upto_at")
