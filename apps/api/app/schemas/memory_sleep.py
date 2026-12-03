from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ObservationStatus = Literal["proposed", "accepted", "rejected"]


class ObservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    text: str
    kind: str = Field(description="pattern | mood | habit")
    status: str = Field(description="proposed | accepted (in chat prompts) | rejected")
    run_id: uuid.UUID | None
    episode_ids: list[uuid.UUID] = Field(default_factory=list, description="what it rests on")
    created_at: datetime
    decided_at: datetime | None


class SleepFactRef(BaseModel):
    id: uuid.UUID
    title: str | None = Field(description="None: the fact was deleted since")
    current: bool


class SleepRef(BaseModel):
    id: uuid.UUID
    title: str | None = Field(description="None: deleted since")


class SleepPreferenceRef(BaseModel):
    id: uuid.UUID
    text: str
    status: str


class SleepItemOut(BaseModel):
    id: str
    kind: str = Field(
        description="merge | merge_proposed (pinned facts: the owner decides) | close | "
        "episode (a fact turned into an event) | observation | help | profile"
    )
    status: str = Field(
        description="done | undone | proposed | accepted | rejected; observation and help "
        "items show their row's own status"
    )
    facts: list[SleepFactRef] = Field(default_factory=list, description="the facts it closed")
    memory: SleepRef | None = Field(default=None, description="the merged fact")
    episode: SleepRef | None = None
    observation: ObservationOut | None = None
    preference: SleepPreferenceRef | None = None
    blocks: list[str] = Field(default_factory=list, description="profile blocks rewritten")
    title: str | None = Field(default=None, description="merge_proposed: the merged fact")
    content: str | None = None
    can_undo: bool = False


class SleepRunOut(BaseModel):
    id: uuid.UUID
    started_at: datetime
    finished_at: datetime | None
    calls: int
    cost_usd: Decimal
    merged: int
    closed: int
    proposed: int
    stopped: str | None = Field(description="max_calls | max_usd | budget | model_unpriced")
    error: str | None = Field(description="an error code; interrupted = the worker stopped")
    items: list[SleepItemOut]


class SleepJournalOut(BaseModel):
    enabled: bool = Field(description="MEMORY_SLEEP_ENABLED and learning on")
    runs: list[SleepRunOut]
