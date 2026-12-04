"""The day planner (#126): the owner's day on their own wall clock (local date + minutes)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal[
    "sleep",
    "morning",
    "focus",
    "coding",
    "chess",
    "tiktok",
    "sport",
    "meal",
    "rest",
    "social",
    "errand",
    "other",
]
HabitIcon = Literal[
    "sleep", "water", "sport", "reading", "chess", "tiktok", "coding", "meditate", "walk", "other"
]
BlockStatus = Literal["planned", "done", "skipped"]
BlockSource = Literal["owner", "chat", "moloko"]
Weekday = Annotated[int, Field(ge=1, le=7)]
StartMin = Annotated[int, Field(ge=0, le=24 * 60 - 5)]
Duration = Annotated[int, Field(ge=5, le=16 * 60)]
Scale = Annotated[int, Field(ge=1, le=5)]


class BlockCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: date
    start_min: StartMin
    duration_min: Duration = 60
    title: str = Field(min_length=1, max_length=120)
    category: Category = "other"
    note: str = Field(default="", max_length=2000)
    # Non-empty: also repeat it on these weekdays from this day on (a routine).
    repeat_weekdays: list[Weekday] = Field(default_factory=list, max_length=7)


class BlockUpdate(BaseModel):
    """Only the fields sent change."""

    model_config = ConfigDict(extra="forbid")

    day: date | None = None
    start_min: StartMin | None = None
    duration_min: Duration | None = None
    title: str | None = Field(default=None, min_length=1, max_length=120)
    category: Category | None = None
    note: str | None = Field(default=None, max_length=2000)
    status: BlockStatus | None = None


class BlockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    day: date
    start_min: int
    duration_min: int
    title: str
    category: Category
    note: str
    status: BlockStatus
    source: BlockSource
    routine_id: uuid.UUID | None
    done_at: datetime | None


class AgentRunOut(BaseModel):
    """A scheduled agent task planned on this day (``/schedules``), read-only on the timeline."""

    schedule_id: uuid.UUID
    title: str
    start_min: int
    every_hours: int | None  # an hourly schedule shows once, with its interval


class RoutineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120)
    category: Category = "other"
    start_min: StartMin
    duration_min: Duration = 60
    weekdays: list[Weekday] = Field(min_length=1, max_length=7)


class RoutineUpdate(BaseModel):
    """Changes the routine for the days not copied yet; copies already on a day stay."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=120)
    category: Category | None = None
    start_min: StartMin | None = None
    duration_min: Duration | None = None
    weekdays: list[Weekday] | None = Field(default=None, min_length=1, max_length=7)
    active: bool | None = None


class RoutineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    category: Category
    start_min: int
    duration_min: int
    weekdays: list[int]
    active: bool
    starts_on: date


class HabitCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=80)
    icon: HabitIcon = "other"
    target: int = Field(default=1, ge=1, le=20)


class HabitUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=80)
    icon: HabitIcon | None = None
    target: int | None = Field(default=None, ge=1, le=20)
    position: int | None = Field(default=None, ge=0, le=100)
    archived: bool | None = None


class HabitOut(BaseModel):
    id: uuid.UUID
    title: str
    icon: HabitIcon
    target: int
    position: int
    archived: bool


class HabitDay(BaseModel):
    """A habit as seen on one day: that day's count and the streak up to it."""

    habit_id: uuid.UUID
    count: int
    streak: int  # days in a row with the target met, ending this day (or the day before)


class HabitCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    count: int = Field(ge=0, le=20)


class NoteIn(BaseModel):
    """Only the fields sent change; ``null`` clears energy or mood."""

    model_config = ConfigDict(extra="forbid")

    plan: str | None = Field(default=None, max_length=5000)
    review: str | None = Field(default=None, max_length=5000)
    energy: Scale | None = None
    mood: Scale | None = None


class NoteOut(BaseModel):
    plan: str = ""
    review: str = ""
    energy: int | None = None
    mood: int | None = None


class DayOut(BaseModel):
    day: date
    blocks: list[BlockOut]  # by start time
    agent_runs: list[AgentRunOut]
    habits: list[HabitDay]
    note: NoteOut


class DaysOut(BaseModel):
    today: date  # in the owner's time zone
    now_min: int  # minutes since the owner's midnight
    timezone: str
    habits: list[HabitOut]  # active ones, in order
    days: list[DayOut]


class Rituals(BaseModel):
    """moloko writes first in the morning (plan) and the evening (review), in the owner's
    time zone, inside the rules of "moloko writes first" (on, not paused, not quiet hours)."""

    model_config = ConfigDict(extra="forbid")

    morning: bool = True
    morning_time: str = Field("08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    evening: bool = True
    evening_time: str = Field("21:30", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class RitualsOut(BaseModel):
    rituals: Rituals
    # Why moloko will not write now even if a ritual is on (outreach off, paused…); None = fine.
    blocked: Literal["server_off", "outreach_off", "paused"] | None


class RitualRunOut(BaseModel):
    sent: bool
    message: str | None
