"""Memory v3: "don't mention" — a fact moloko still knows but does not bring up by itself.

Revision ID: 0040_memory_mention
Revises: 0039_memory_sleep
Create Date: 2026-12-03 22:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040_memory_mention"
down_revision: str | Sequence[str] | None = "0039_memory_sleep"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "memories",
        sa.Column("mention", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("memories", "mention")
