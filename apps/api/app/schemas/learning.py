from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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
