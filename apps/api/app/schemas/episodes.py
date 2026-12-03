from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EpisodeOut(BaseModel):
    """Something that happened in the owner's life: what, when, what they felt (their own
    words) and how it ended."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID | None
    title: str
    what: str
    happened_at: date
    happened_until: date | None
    feeling: str | None = Field(description="The owner's own words; never inferred.")
    valence: int | None = Field(description="-2 (very bad) .. 2 (very good), with a feeling.")
    outcome: str | None
    status: Literal["open", "closed"]
    tags: list[str]
    source_message_id: uuid.UUID | None = Field(
        description="A learned episode: the owner's chat message it came from."
    )
    created_by: str = Field(description="user | learned (moloko learned it from a chat)")
    created_at: datetime
    updated_at: datetime


class EpisodeUpdate(BaseModel):
    """Only the fields sent change; ``null`` clears an optional one."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    # The length limit is MEMORY_ENTRY_MAX_CHARS (checked by the service).
    what: str | None = Field(default=None, min_length=1, max_length=100_000)
    happened_at: date | None = None
    happened_until: date | None = None
    feeling: str | None = Field(default=None, max_length=200)
    valence: int | None = Field(default=None, ge=-2, le=2)
    outcome: str | None = Field(default=None, max_length=100_000)
    status: Literal["open", "closed"] | None = None
    tags: list[str] | None = Field(default=None, max_length=8)
