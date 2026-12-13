"""A GIN index for full-text search over search chunks.

Revision ID: 0052_search_words_index
Revises: 0051_agent_template_key
Create Date: 2026-12-14 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052_search_words_index"
down_revision: str | Sequence[str] | None = "0051_agent_template_key"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_search_chunks_words",
        "search_chunks",
        [sa.literal_column("to_tsvector('simple'::regconfig, (title || ' ') || text)")],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_search_chunks_words", table_name="search_chunks")
