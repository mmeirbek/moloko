"""Voice removed from moloko (owner's decision, 2026-12-19): the role's reading-aloud voice and
the mark on messages moloko said first in voice mode go.

Revision ID: 0058_drop_voice
Revises: 0057_artifacts
Create Date: 2026-12-19 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0058_drop_voice"
down_revision: str | Sequence[str] | None = "0057_artifacts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("personas", "voice")
    op.drop_column("messages", "initiative")


def downgrade() -> None:
    # The values are gone; the columns come back empty.
    op.add_column("messages", sa.Column("initiative", sa.String(length=16), nullable=True))
    op.add_column(
        "personas", sa.Column("voice", sa.String(length=40), server_default="", nullable=False)
    )
