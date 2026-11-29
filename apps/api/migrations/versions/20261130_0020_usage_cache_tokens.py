"""Prompt-cache tokens in the usage ledger (owner, 2026-11-30: costs must be counted).

* ``usage_records.cache_write_tokens`` / ``cache_read_tokens`` — Anthropic reports prompt-cache
  tokens apart from ``input_tokens``; they are priced differently. Existing rows: 0 (no call
  used the cache before this revision). ``python -m app.cli reprice-usage`` fills in
  ``cost_usd`` for old rows from the built-in price list.

Revision ID: 0020_usage_cache_tokens
Revises: 0019_agent_animal
Create Date: 2026-11-30 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_usage_cache_tokens"
down_revision: str | Sequence[str] | None = "0019_agent_animal"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for column in ("cache_write_tokens", "cache_read_tokens"):
        op.add_column(
            "usage_records",
            sa.Column(column, sa.Integer(), server_default="0", nullable=False),
        )


def downgrade() -> None:
    op.drop_column("usage_records", "cache_read_tokens")
    op.drop_column("usage_records", "cache_write_tokens")
