"""Chess, part 1: the owner's lichess / chess.com accounts, imported games with the engine's
analysis, and the owner's mistakes.

Revision ID: 0033_chess
Revises: 0030_drop_learning
Create Date: 2026-12-03 03:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033_chess"
down_revision: str | Sequence[str] | None = "0030_drop_learning"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _times() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def _user_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["user_id"], ["users.id"], name=op.f(f"fk_{table}_user_id_users"), ondelete="CASCADE"
    )


def upgrade() -> None:
    op.create_table(
        "chess_accounts",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("site", sa.String(length=16), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("synced_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("etag", sa.String(length=200), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        *_times(),
        _user_fk("chess_accounts"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chess_accounts")),
        sa.UniqueConstraint("user_id", "site", name="uq_chess_accounts_user_site"),
    )
    op.create_table(
        "chess_games",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("site", sa.String(length=16), nullable=False),
        sa.Column("site_game_id", sa.String(length=64), nullable=False),
        sa.Column("url", sa.String(length=300), server_default="", nullable=False),
        sa.Column("played_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("my_color", sa.String(length=5), nullable=False),
        sa.Column("white", sa.String(length=64), nullable=False),
        sa.Column("black", sa.String(length=64), nullable=False),
        sa.Column("white_rating", sa.Integer(), nullable=True),
        sa.Column("black_rating", sa.Integer(), nullable=True),
        sa.Column("result", sa.String(length=8), nullable=False),
        sa.Column("my_result", sa.String(length=8), nullable=False),
        sa.Column("speed", sa.String(length=24), server_default="", nullable=False),
        sa.Column("time_control", sa.String(length=32), server_default="", nullable=False),
        sa.Column("eco", sa.String(length=8), server_default="", nullable=False),
        sa.Column("opening", sa.String(length=200), server_default="", nullable=False),
        sa.Column("pgn", sa.Text(), nullable=False),
        sa.Column("analysis_status", sa.String(length=16), server_default="queued", nullable=False),
        sa.Column("priority", sa.Integer(), server_default="1", nullable=False),
        sa.Column("evals", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("accuracy", sa.Float(), nullable=True),
        sa.Column("blunders", sa.Integer(), server_default="0", nullable=False),
        sa.Column("mistakes", sa.Integer(), server_default="0", nullable=False),
        sa.Column("inaccuracies", sa.Integer(), server_default="0", nullable=False),
        sa.Column("review", sa.Text(), nullable=True),
        sa.Column("review_kind", sa.String(length=16), nullable=True),
        sa.Column("review_model", sa.String(length=200), nullable=True),
        sa.Column("analysis_error", sa.Text(), nullable=True),
        sa.Column("analysed_at", sa.DateTime(timezone=True), nullable=True),
        *_times(),
        _user_fk("chess_games"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chess_games")),
        sa.UniqueConstraint("user_id", "site", "site_game_id", name="uq_chess_games_site_game"),
    )
    op.create_index("ix_chess_games_user_played", "chess_games", ["user_id", "played_at"])
    op.create_index("ix_chess_games_status", "chess_games", ["analysis_status", "priority"])
    op.create_table(
        "chess_mistakes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("game_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("ply", sa.Integer(), nullable=False),
        sa.Column("fen", sa.String(length=100), nullable=False),
        sa.Column("played_san", sa.String(length=16), nullable=False),
        sa.Column("best_san", sa.String(length=16), nullable=False),
        sa.Column("lines", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("win_before", sa.Float(), nullable=False),
        sa.Column("win_after", sa.Float(), nullable=False),
        sa.Column("win_drop", sa.Float(), nullable=False),
        sa.Column("severity", sa.String(length=12), nullable=False),
        sa.Column("phase", sa.String(length=12), nullable=False),
        sa.Column("tags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("clock_ms", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["game_id"],
            ["chess_games.id"],
            name=op.f("fk_chess_mistakes_game_id_chess_games"),
            ondelete="CASCADE",
        ),
        _user_fk("chess_mistakes"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chess_mistakes")),
    )
    op.create_index(
        "ix_chess_mistakes_user_severity", "chess_mistakes", ["user_id", "severity"]
    )


def downgrade() -> None:
    op.drop_index("ix_chess_mistakes_user_severity", table_name="chess_mistakes")
    op.drop_table("chess_mistakes")
    op.drop_index("ix_chess_games_status", table_name="chess_games")
    op.drop_index("ix_chess_games_user_played", table_name="chess_games")
    op.drop_table("chess_games")
    op.drop_table("chess_accounts")
