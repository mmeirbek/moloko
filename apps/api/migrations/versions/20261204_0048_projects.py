"""Projects and favourites (#128): the owner's projects, a chat's or task's project, a star.

Revision ID: 0048_projects
Revises: 0047_chess_coach
Create Date: 2026-12-04 03:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048_projects"
down_revision: str | Sequence[str] | None = "0047_chess_coach"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("conversations", "tasks")


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("created_by", sa.String(length=16), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_projects_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
        sa.UniqueConstraint("user_id", "name", name=op.f("uq_projects_user_id")),
    )
    for table in TABLES:
        op.add_column(table, sa.Column("project_id", sa.Uuid(), nullable=True))
        op.add_column(
            table, sa.Column("project_checked_at", sa.DateTime(timezone=True), nullable=True)
        )
        op.add_column(table, sa.Column("starred_at", sa.DateTime(timezone=True), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_{table}_project_id_projects"),
            table,
            "projects",
            ["project_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_index(op.f(f"ix_{table}_project_id"), table, ["project_id"], unique=False)
    # Only the last month is sorted after the fact (a few per worker tick); older work stays
    # without a project unless the owner moves it.
    op.execute(
        "UPDATE conversations SET project_checked_at = now() "
        "WHERE last_message_at < now() - interval '30 days'"
    )
    op.execute(
        "UPDATE tasks SET project_checked_at = now() WHERE created_at < now() - interval '30 days'"
    )


def downgrade() -> None:
    for table in TABLES:
        op.drop_index(op.f(f"ix_{table}_project_id"), table_name=table)
        op.drop_constraint(op.f(f"fk_{table}_project_id_projects"), table, type_="foreignkey")
        op.drop_column(table, "starred_at")
        op.drop_column(table, "project_checked_at")
        op.drop_column(table, "project_id")
    op.drop_table("projects")
