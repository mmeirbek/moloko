"""An agent remembers the built-in template it was made from, so a newer one can be offered.

Agents made before this learn their template from their ``agent.created`` audit row (it has
named the template since 2026-11-02). Their version stays unknown (NULL): the owner is
offered the template once if it differs from the agent today.

Revision ID: 0050_agent_template_key
Revises: 0049_message_initiative
Create Date: 2026-12-13 12:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0050_agent_template_key"
down_revision: str | Sequence[str] | None = "0049_message_initiative"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("template_key", sa.String(length=64), nullable=True))
    op.add_column("agents", sa.Column("template_version", sa.String(length=16), nullable=True))
    op.execute(
        """
        UPDATE agents SET template_key = left(a.details->>'template', 64)
        FROM audit_logs a
        WHERE a.action = 'agent.created'
          AND a.details->>'template_source' = 'builtin'
          AND a.resource_id = agents.id::text
          AND agents.agent_type = 'autonomous'
        """
    )


def downgrade() -> None:
    op.drop_column("agents", "template_version")
    op.drop_column("agents", "template_key")
