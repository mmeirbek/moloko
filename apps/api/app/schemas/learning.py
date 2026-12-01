from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class TopicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    notes: str
    source: str = Field(description="chat (moloko noticed it) | manual")
    status: str = Field(description="active | archived")
    created_at: datetime
    cards: int = 0
    due: int = 0


class TopicCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    notes: str = Field(default="", max_length=4000)


class TopicUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=4000)
    status: str | None = Field(default=None, pattern="^(active|archived)$")


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    topic_id: uuid.UUID
    topic_title: str = ""
    question: str
    answer: str
    due: datetime
    reps: int
    lapses: int


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int = Field(ge=1, le=4, description="1 again · 2 hard · 3 good · 4 easy")


class LearningOut(BaseModel):
    enabled: bool
    available: bool
    topics: int
    due: int
    reviewed_week: int
    topics_week: list[str]


class LearningSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class StudyPreferencesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    daily_goal_minutes: int
    weekly_goal_days: int
    reminder_time: str = Field(description="HH:MM in the owner's time zone")
    timezone: str
    quiet_start: str
    quiet_end: str
    reminders_enabled: bool
    comeback_enabled: bool


class StudyPreferencesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_goal_minutes: int | None = Field(default=None, ge=5, le=240)
    weekly_goal_days: int | None = Field(default=None, ge=1, le=7)
    reminder_time: str | None = None
    timezone: str | None = Field(default=None, max_length=64)
    quiet_start: str | None = None
    quiet_end: str | None = None
    reminders_enabled: bool | None = None
    comeback_enabled: bool | None = None

    @field_validator("reminder_time", "quiet_start", "quiet_end")
    @classmethod
    def _hhmm(cls, value: str | None) -> str | None:
        if value is not None and not _HHMM.match(value):
            raise ValueError("use HH:MM")
        return value

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError("unknown time zone") from None
        return value


class StudySessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str = Field(description="review | comeback | mixed")
    started_at: datetime
    ended_at: datetime | None
    minutes: int
    cards_reviewed: int
    completed: bool


class SessionStart(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["review", "comeback", "mixed"] = "review"


class SessionFinish(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minutes: int | None = Field(default=None, ge=1, le=180)


class StreakOut(BaseModel):
    current: int
    longest: int
    freezes: int
    studied_today: bool
    last_study_date: date | None


class WeekDayOut(BaseModel):
    date: date
    studied: bool
    minutes: int


class GoalOut(BaseModel):
    daily_minutes: int
    minutes_today: int
    weekly_days: int
    days_studied: int
    week: list[WeekDayOut]


class ComebackOut(BaseModel):
    needed: bool
    missed_days: int


class ReminderOut(BaseModel):
    enabled: bool
    time: str
    timezone: str
    next_at: datetime | None


class TodayOut(BaseModel):
    date: date
    due: int
    reviewed_today: int
    minutes_today: int
    next_action: str = Field(description="comeback | review | session | done")
    streak: StreakOut
    goal: GoalOut
    week_focus: str = ""
    comeback: ComebackOut
    reminder: ReminderOut
    session: StudySessionOut | None
    cards: list[CardOut]


class WeekTopicOut(BaseModel):
    id: uuid.UUID
    title: str
    reviews: int
    due: int


class FocusSuggestionOut(BaseModel):
    topic_id: uuid.UUID
    title: str
    reason: str = Field(description="due | recent")


class WeeklyPlanOut(BaseModel):
    week_start: date
    goal_days: int
    focus_topic_id: uuid.UUID | None
    focus_title: str = ""
    focus_note: str
    reviewed_at: datetime


class WeeklyPlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_start: date = Field(description="The week being reviewed; its Monday")
    goal_days: int = Field(ge=1, le=7)
    focus_topic_id: uuid.UUID | None = None
    focus_note: str = Field(default="", max_length=280)


class WeekStreakOut(BaseModel):
    current: int
    longest: int
    freezes: int


class WeekOut(BaseModel):
    week_start: date
    week_end: date
    is_current: bool
    days: list[WeekDayOut]
    days_studied: int
    goal_days: int
    goal_met: bool
    minutes: int
    reviews: int
    sessions: int
    best_day: date | None
    best_day_minutes: int
    streak: WeekStreakOut
    topics: list[WeekTopicOut]
    plan: WeeklyPlanOut | None
    next_plan: WeeklyPlanOut | None
    suggestion: FocusSuggestionOut | None
