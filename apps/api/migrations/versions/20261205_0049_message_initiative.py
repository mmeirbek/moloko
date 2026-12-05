"""Voice mode: a message moloko said first, without a question (greeting or follow-up).

Revision ID: 0049_message_initiative
Revises: 0048_projects
Create Date: 2026-12-05 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049_message_initiative"
down_revision: str | Sequence[str] | None = "0048_projects"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("initiative", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "initiative")
