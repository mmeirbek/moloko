"""Where each cost comes from (live / estimate / backfill), so a later re-pricing of old calls
never counts against today's budget.

Existing rows with a cost above zero were priced by ``reprice-usage`` (the only way old rows
got a cost before this revision on a server that ran without prices), so they become
``backfill``. Rows priced live since Sprint 9 on another server would be counted as backfill
once too: at most one month of budget history is affected.

Revision ID: 0028_usage_cost_basis
Revises: 0027_access_tokens
Create Date: 2026-12-01 06:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028_usage_cost_basis"
down_revision: str | Sequence[str] | None = "0027_access_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "usage_records",
        sa.Column("cost_basis", sa.String(length=16), server_default="live", nullable=False),
    )
    op.execute("UPDATE usage_records SET cost_basis = 'backfill' WHERE cost_usd > 0")


def downgrade() -> None:
    op.drop_column("usage_records", "cost_basis")
