"""The teacher and coach roles are gone (2026-12-03): delete them.

moloko is the owner's personal assistant; learning moved to moloko learn. Chats that used one of
these roles keep going without a role (the foreign key sets NULL). If one of them was the default
role, the friend becomes the default again.

Revision ID: 0031_drop_teacher_coach
Revises: 0030_drop_learning
Create Date: 2026-12-03 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031_drop_teacher_coach"
down_revision: str | Sequence[str] | None = "0030_drop_learning"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(sa.text("DELETE FROM personas WHERE builtin AND key IN ('teacher', 'coach')"))
    op.execute(
        sa.text(
            "UPDATE personas SET is_default = true WHERE builtin AND key = 'friend' "
            "AND NOT EXISTS (SELECT 1 FROM personas d "
            "WHERE d.user_id = personas.user_id AND d.is_default)"
        )
    )


def downgrade() -> None:
    # Nothing to restore: older code adds missing built-in roles the next time it lists them.
    pass
