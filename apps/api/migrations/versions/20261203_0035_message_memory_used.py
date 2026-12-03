"""Memory v3: what a chat answer used — facts with their numbers, profile blocks, recall.

Revision ID: 0035_message_memory_used
Revises: 0033_chess
Create Date: 2026-12-03 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0035_message_memory_used"
down_revision: str | Sequence[str] | None = "0033_chess"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("memory_used", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("messages", "memory_used")
