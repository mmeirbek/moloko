"""Teacher mode (Sprint 16): what the owner is learning or struggles with, review cards
scheduled with FSRS (py-fsrs, MIT), and every review.

Sprint 19 adds the retention loop: an append-only activity log, study preferences, focus
sessions, the streak state and a log of the nudges moloko sent (one a day at most)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class LearningTopic(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "learning_topics"
    __table_args__ = (Index("ix_learning_topics_user_status", "user_id", "status"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")
    source: Mapped[str] = mapped_column(String(16))  # chat | manual
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")


class ReviewCard(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "review_cards"
    __table_args__ = (Index("ix_review_cards_user_due", "user_id", "due"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    topic_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_topics.id", ondelete="CASCADE")
    )
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    fsrs: Mapped[dict[str, Any]] = mapped_column(default=dict)  # fsrs.Card.to_dict()
    due: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
    reps: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    lapses: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ReviewLog(UUIDPrimaryKey, Base):
    __tablename__ = "review_logs"
    __table_args__ = (Index("ix_review_logs_user_at", "user_id", "reviewed_at"),)

    card_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("review_cards.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    rating: Mapped[int] = mapped_column(Integer)  # 1 again · 2 hard · 3 good · 4 easy
    reviewed_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )


class LearningEvent(UUIDPrimaryKey, Base):
    """One thing the owner did: a review, a focus session, a comeback. Append-only.

    Streaks, minutes and the weekly goal are derived from these rows, so a corrected or
    deleted card never erases the fact that the owner studied."""

    __tablename__ = "learning_events"
    __table_args__ = (Index("ix_learning_events_user_at", "user_id", "occurred_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(24))  # review | session | comeback
    minutes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # The card or session it came from (no FK: it may point at either table).
    ref_id: Mapped[uuid.UUID | None] = mapped_column()
    occurred_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )
    data: Mapped[dict[str, Any]] = mapped_column(default=dict, server_default=text("'{}'::jsonb"))


class StudyPreferences(UUIDPrimaryKey, Timestamps, Base):
    """How the owner wants to study: goals, reminder time, quiet hours, time zone."""

    __tablename__ = "study_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    daily_goal_minutes: Mapped[int] = mapped_column(Integer, default=15, server_default="15")
    weekly_goal_days: Mapped[int] = mapped_column(Integer, default=4, server_default="4")
    reminder_time: Mapped[str] = mapped_column(String(5), default="18:00", server_default="18:00")
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", server_default="UTC")
    quiet_start: Mapped[str] = mapped_column(String(5), default="22:00", server_default="22:00")
    quiet_end: Mapped[str] = mapped_column(String(5), default="08:00", server_default="08:00")
    reminders_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    comeback_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class StudySession(UUIDPrimaryKey, Timestamps, Base):
    """A short focus session the owner starts by hand (5 minutes is the comeback size)."""

    __tablename__ = "study_sessions"
    __table_args__ = (Index("ix_study_sessions_user_started", "user_id", "started_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16), default="review", server_default="review")
    started_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column()
    minutes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cards_reviewed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    completed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class StreakState(UUIDPrimaryKey, Timestamps, Base):
    """The owner's streak in their own time zone, plus freeze tokens for one missed day."""

    __tablename__ = "streak_state"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    current: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    longest: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_study_date: Mapped[date | None] = mapped_column(Date)
    freezes: Mapped[int] = mapped_column(Integer, default=2, server_default="2")
    freeze_used_on: Mapped[date | None] = mapped_column(Date)


class WeeklyPlan(UUIDPrimaryKey, Timestamps, Base):
    """The owner's intention for one Monday-to-Sunday week: how many days to study and what
    to focus on. The row is written by the weekly review at the end of the previous week."""

    __tablename__ = "weekly_plans"
    __table_args__ = (UniqueConstraint("user_id", "week_start", name="uq_weekly_plans_user_week"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    week_start: Mapped[date] = mapped_column(Date)  # always a Monday
    goal_days: Mapped[int] = mapped_column(Integer, default=4, server_default="4")
    focus_topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("learning_topics.id", ondelete="SET NULL")
    )
    focus_note: Mapped[str] = mapped_column(String(280), default="", server_default="")
    reviewed_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )


class LearningProject(UUIDPrimaryKey, Timestamps, Base):
    """A real thing the owner wants to ship — the third loop. One active project at a time:
    the weekly milestones are the bridge between reviewing cards and finishing the thing."""

    __tablename__ = "learning_projects"
    __table_args__ = (Index("ix_learning_projects_user_status", "user_id", "status"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(160))
    goal: Mapped[str] = mapped_column(Text, default="", server_default="")  # what "done" means
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    deadline: Mapped[date | None] = mapped_column(Date)
    shipped_at: Mapped[datetime | None] = mapped_column()
    last_worked_at: Mapped[datetime | None] = mapped_column()


class ProjectMilestone(UUIDPrimaryKey, Timestamps, Base):
    """One small step of a project, planned for a Monday-to-Sunday week or left for later."""

    __tablename__ = "project_milestones"
    __table_args__ = (Index("ix_project_milestones_project_week", "project_id", "week_start"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_projects.id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String(200))
    week_start: Mapped[date | None] = mapped_column(Date)  # Monday; NULL = later
    done_at: Mapped[datetime | None] = mapped_column()
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class NotificationLog(UUIDPrimaryKey, Base):
    """Every study nudge moloko sent (never more than one a day). ``acted_at`` is set by
    the next learning event, which is how "three ignored nudges in a row" is measured."""

    __tablename__ = "notification_log"
    __table_args__ = (
        Index("ix_notification_log_user_sent", "user_id", "sent_at"),
        UniqueConstraint("user_id", "dedupe_key", name="uq_notification_log_user_dedupe"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(24))  # study_reminder | comeback
    channel: Mapped[str] = mapped_column(String(16), default="in_app", server_default="in_app")
    dedupe_key: Mapped[str] = mapped_column(String(64))
    sent_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )
    acted_at: Mapped[datetime | None] = mapped_column()
    data: Mapped[dict[str, Any]] = mapped_column(default=dict, server_default=text("'{}'::jsonb"))
