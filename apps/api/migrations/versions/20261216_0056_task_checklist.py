"""A task's checklist: the short plan its agent keeps while it works (plan_update, Claude
Code's TodoWrite, Codex's plan), shown live on the task page.

Revision ID: 0056_task_checklist
Revises: 0055_file_edit_tools
Create Date: 2026-12-16 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0056_task_checklist"
down_revision: str | Sequence[str] | None = "0055_file_edit_tools"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column(
            "checklist",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("tasks", "checklist")
