"""The nightly memory tidy-up (memory v3, ``app/memory/sleep.py``): one row per run with what
it changed, and the patterns it noticed (observations), which wait for the owner."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKey


class MemorySleepRun(UUIDPrimaryKey, Base):
    """One tidy-up. The row is written before the first model call and finished even when the
    run fails (``error``) or hits a cap (``stopped``), so a failure never looks like success.

    ``items`` is the journal the owner reads and undoes: ``{id, kind, status, ...}`` with kind
    ``merge`` | ``merge_proposed`` | ``close`` | ``episode`` | ``kept`` | ``observation`` |
    ``help`` | ``profile`` (``app/memory/sleep_steps.py`` writes them)."""

    __tablename__ = "memory_sleep_runs"
    __table_args__ = (Index("ix_memory_sleep_runs_user_started", "user_id", "started_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )
    finished_at: Mapped[datetime | None]
    calls: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), default=Decimal(0), server_default="0"
    )
    merged: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    closed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    proposed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Why the run stopped early on purpose: max_calls | max_usd | budget | model_unpriced.
    stopped: Mapped[str | None] = mapped_column(String(16))
    error: Mapped[str | None] = mapped_column(String(64))  # an error code, never text
    items: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=sql_text("'[]'::jsonb")
    )


class Observation(UUIDPrimaryKey, Base):
    """A pattern the tidy-up noticed over the owner's episodes and feedback ("плохо спит перед
    дедлайнами"). An inference, not the owner's words: never a fact, and in no prompt until the
    owner accepts it (mood and health are sensitive)."""

    __tablename__ = "observations"
    __table_args__ = (
        Index("ix_observations_user_status", "user_id", "status"),
        CheckConstraint("kind IN ('pattern', 'mood', 'habit')", name="kind"),
        CheckConstraint("status IN ('proposed', 'accepted', 'rejected')", name="status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("memory_sleep_runs.id", ondelete="SET NULL")
    )
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(8))
    # What it rests on: {"episodes": [ids], "facts": [ids]}.
    evidence: Mapped[dict[str, Any]] = mapped_column(server_default=sql_text("'{}'::jsonb"))
    status: Mapped[str] = mapped_column(String(10), server_default="proposed")
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )
    decided_at: Mapped[datetime | None]
