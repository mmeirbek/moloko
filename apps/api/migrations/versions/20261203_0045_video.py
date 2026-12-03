"""Video studio (#68): projects, media assets, renders, posts.

Revision ID: 0045_video
Revises: 0044_workspace_checkpoints
Create Date: 2026-12-03 03:00:00+00:00

Re-chained after the agent turns, outbox and checkpoints migrations (0042 to 0044).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0045_video"
down_revision: str | Sequence[str] | None = "0044_workspace_checkpoints"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _base(table: str) -> list[sa.Column | sa.Constraint]:  # type: ignore[type-arg]
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f(f"fk_{table}_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
    ]


def _project_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["project_id"],
        ["video_projects.id"],
        name=op.f(f"fk_{table}_project_id_video_projects"),
        ondelete="CASCADE",
    )


def _jsonb() -> postgresql.JSONB:
    return postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "video_projects",
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="idea", nullable=False),
        sa.Column("language", sa.String(length=8), server_default="ru", nullable=False),
        sa.Column("idea", sa.Text(), server_default="", nullable=False),
        sa.Column("hook", sa.String(length=200), server_default="", nullable=False),
        sa.Column("script", _jsonb(), nullable=False),
        sa.Column("voice_mode", sa.String(length=8), server_default="own", nullable=False),
        sa.Column("voice_asset_id", sa.Uuid(), nullable=True),
        sa.Column("planned_for", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), server_default="", nullable=False),
        *_base("video_projects"),
    )
    op.create_index(
        "ix_video_projects_user_status", "video_projects", ["user_id", "status"], unique=False
    )
    op.create_table(
        "media_assets",
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=True),
        sa.Column("author", sa.String(length=200), nullable=True),
        sa.Column("licence", sa.String(length=200), nullable=True),
        sa.Column("attribution", sa.String(length=500), nullable=True),
        sa.Column("filename", sa.String(length=200), server_default="", nullable=False),
        sa.Column("content_type", sa.String(length=100), server_default="", nullable=False),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("bytes", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("duration_s", sa.Float(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("meta", _jsonb(), nullable=False),
        _project_fk("media_assets"),
        *_base("media_assets"),
    )
    op.create_index(
        "ix_media_assets_project_kind", "media_assets", ["project_id", "kind"], unique=False
    )
    op.create_table(
        "video_renders",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="queued", nullable=False),
        sa.Column("step", sa.String(length=16), server_default="", nullable=False),
        sa.Column("edl", _jsonb(), nullable=False),
        sa.Column("output_asset_id", sa.Uuid(), nullable=True),
        sa.Column("poster_asset_id", sa.Uuid(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("timings", _jsonb(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        _project_fk("video_renders"),
        sa.ForeignKeyConstraint(
            ["output_asset_id"],
            ["media_assets.id"],
            name=op.f("fk_video_renders_output_asset_id_media_assets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["poster_asset_id"],
            ["media_assets.id"],
            name=op.f("fk_video_renders_poster_asset_id_media_assets"),
            ondelete="SET NULL",
        ),
        *_base("video_renders"),
    )
    op.create_index(
        "ix_video_renders_project_created",
        "video_renders",
        ["project_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_video_renders_status", "video_renders", ["status"], unique=False)
    op.create_table(
        "video_posts",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("render_id", sa.Uuid(), nullable=True),
        sa.Column("platform", sa.String(length=16), nullable=False),
        sa.Column("url", sa.String(length=1000), server_default="", nullable=False),
        sa.Column("external_id", sa.String(length=200), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("method", sa.String(length=16), server_default="manual", nullable=False),
        sa.Column("ai_label", sa.Boolean(), server_default="false", nullable=False),
        _project_fk("video_posts"),
        sa.ForeignKeyConstraint(
            ["render_id"],
            ["video_renders.id"],
            name=op.f("fk_video_posts_render_id_video_renders"),
            ondelete="SET NULL",
        ),
        *_base("video_posts"),
    )
    op.create_index("ix_video_posts_project", "video_posts", ["project_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_video_posts_project", table_name="video_posts")
    op.drop_table("video_posts")
    op.drop_index("ix_video_renders_status", table_name="video_renders")
    op.drop_index("ix_video_renders_project_created", table_name="video_renders")
    op.drop_table("video_renders")
    op.drop_index("ix_media_assets_project_kind", table_name="media_assets")
    op.drop_table("media_assets")
    op.drop_index("ix_video_projects_user_status", table_name="video_projects")
    op.drop_table("video_projects")
