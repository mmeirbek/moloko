from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey

# Times of the day planner (#126) are the owner's wall clock: a local date plus minutes from
# midnight, never a UTC moment — a plan stays at "18:00" when the owner changes time zone.


class DayRoutine(UUIDPrimaryKey, Timestamps, Base):
    """A block that repeats on some weekdays; copied into ``day_blocks`` when a day is read."""

    __tablename__ = "day_routines"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(16))
    start_min: Mapped[int] = mapped_column(SmallInteger)
    duration_min: Mapped[int] = mapped_column(SmallInteger)
    weekdays: Mapped[list[int]] = mapped_column(JSONB)  # 1 = Monday … 7 = Sunday (like schedules)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    starts_on: Mapped[date] = mapped_column(Date)  # no copies before this day


class DayBlock(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "day_blocks"
    __table_args__ = (
        Index("ix_day_blocks_user_day", "user_id", "day"),
        # One copy of a routine per day; a deleted copy stays as ``skipped`` (its tombstone).
        UniqueConstraint("routine_id", "day", name="uq_day_blocks_routine_day"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    start_min: Mapped[int] = mapped_column(SmallInteger)
    duration_min: Mapped[int] = mapped_column(SmallInteger)
    title: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(Text, server_default="")
    status: Mapped[str] = mapped_column(String(8), server_default="planned")
    source: Mapped[str] = mapped_column(String(8), server_default="owner")  # owner|chat|moloko
    routine_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("day_routines.id", ondelete="SET NULL")
    )
    done_at: Mapped[datetime | None]


class Habit(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "habits"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(80))
    icon: Mapped[str] = mapped_column(String(16))
    target: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))  # per day
    position: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    archived_at: Mapped[datetime | None]


class HabitCheck(Base):
    __tablename__ = "habit_checks"

    habit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("habits.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    count: Mapped[int] = mapped_column(SmallInteger)


class DayNote(Timestamps, Base):
    """The morning plan and the evening review of a day, with the owner's check-in."""

    __tablename__ = "day_notes"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    plan: Mapped[str] = mapped_column(Text, server_default="")
    review: Mapped[str] = mapped_column(Text, server_default="")
    energy: Mapped[int | None] = mapped_column(SmallInteger)  # 1..5
    mood: Mapped[int | None] = mapped_column(SmallInteger)  # 1..5
