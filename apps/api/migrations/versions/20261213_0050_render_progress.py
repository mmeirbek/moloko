"""Video renders: the ffmpeg step's progress (0-100) while it runs.

Revision ID: 0050_render_progress
Revises: 0049_message_initiative
Create Date: 2026-12-13 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0050_render_progress"
down_revision: str | Sequence[str] | None = "0049_message_initiative"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("video_renders", sa.Column("progress", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("video_renders", "progress")
