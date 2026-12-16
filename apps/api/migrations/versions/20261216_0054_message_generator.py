"""Which process writes a streaming chat answer (the API, or the worker for Telegram).

Each process's startup marks only its own leftover answers interrupted: before this, only the
API's startup did it, so a worker that died mid-answer kept the chat busy until the API
restarted, and an API restart failed the worker's live answer.

Revision ID: 0054_message_generator
Revises: 0053_tool_call_step_identity
Create Date: 2026-12-16 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0054_message_generator"
down_revision: str | Sequence[str] | None = "0053_tool_call_step_identity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("generator", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "generator")
