"""A voice per role for reading answers aloud (Sprint 15).

Revision ID: 0024_persona_voice
Revises: 0023_personas
Create Date: 2026-12-01 00:30:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024_persona_voice"
down_revision: str | Sequence[str] | None = "0023_personas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VOICES = {
    "friend": "coral",
    "mentor": "onyx",
    "teacher": "sage",
    "coach": "nova",
    "reviewer": "ash",
}


def upgrade() -> None:
    op.add_column(
        "personas", sa.Column("voice", sa.String(length=40), server_default="", nullable=False)
    )
    for key, voice in VOICES.items():
        op.execute(
            sa.text("UPDATE personas SET voice = :v WHERE builtin AND key = :k").bindparams(
                v=voice, k=key
            )
        )


def downgrade() -> None:
    op.drop_column("personas", "voice")
