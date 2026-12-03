from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.agents.state import MemoryType


class MemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_id: uuid.UUID | None
    memory_type: str
    project: str | None
    title: str
    content: str
    pinned: bool
    mention: bool = Field(
        description="False = don't mention: known, found by memory search, never put into a "
        "prompt by itself."
    )
    revision: int
    created_by: str = Field(
        description="user | agent | system | learned (moloko learned it) | chat (said in a chat)"
    )
    created_at: datetime
    updated_at: datetime
    valid_from: datetime
    valid_to: datetime | None = Field(description="Set = no longer true (kept as history).")
    superseded_by: uuid.UUID | None = Field(description="The fact that replaced this one.")
    source_message_id: uuid.UUID | None = Field(
        description="A learned fact: the owner's chat message it came from."
    )


class MemoryLearning(BaseModel):
    """Settings → Memory: learn facts about the owner from chats automatically."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool
    available: bool = Field(
        True, description="False when the server switched learning off (MEMORY_LEARN_ENABLED)."
    )


class MemoryCreate(BaseModel):
    """``user`` = shared facts about the owner (no agent); ``project`` needs a project name;
    ``agent`` / ``task_context`` / ``conversation_context`` belong to one agent."""

    model_config = ConfigDict(extra="forbid")

    memory_type: MemoryType
    agent_id: uuid.UUID | None = None
    project: str | None = Field(default=None, min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    # The length limit is MEMORY_ENTRY_MAX_CHARS (checked by the service).
    content: str = Field(min_length=1, max_length=100_000)
    pinned: bool = False


class MemoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, min_length=1, max_length=100_000)
    project: str | None = Field(default=None, min_length=1, max_length=100)
    pinned: bool | None = None
    mention: bool | None = None


class MemoryWrong(BaseModel):
    """ "wrong" on a fact an answer used: it is closed; ``content`` (the owner's own words)
    replaces it as a new fact. Without ``content`` the fact is only closed, and the right text
    can follow in a second call."""

    model_config = ConfigDict(extra="forbid")

    content: str | None = Field(default=None, min_length=1, max_length=100_000)


class MemoryRevisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    revision: int
    memory_type: str
    agent_id: uuid.UUID | None
    project: str | None
    title: str
    content: str
    pinned: bool
    changed_by: str
    created_at: datetime


class MemoryContextOut(BaseModel):
    """Exactly what an agent's prompt receives from memory, and how much of the budget."""

    enabled: bool
    text: str
    included: list[uuid.UUID]
    omitted: list[uuid.UUID]
    chars: int
    max_chars: int


class UsedFactOut(BaseModel):
    """A fact an answer was shown, as it is now. ``closed`` = the owner (or moloko) said it is
    no longer true; ``replaced`` = corrected, ``replacement`` is the current text; ``gone`` =
    deleted (only the number is left)."""

    n: int
    id: uuid.UUID
    status: Literal["current", "closed", "replaced", "gone"]
    title: str = ""
    content: str = ""
    mention: bool = True
    created_by: str | None = None
    replacement: str | None = None


class UsedEpisodeOut(BaseModel):
    n: int
    id: uuid.UUID
    status: Literal["open", "closed", "gone"]
    title: str = ""
    what: str = ""
    happened_at: date | None = None


class UsedPreferenceOut(BaseModel):
    id: uuid.UUID
    status: Literal["active", "proposed", "off", "gone"]
    text: str = ""


class UsedObservationOut(BaseModel):
    """An accepted pattern from the nightly tidy-up that the answer was shown."""

    id: uuid.UUID
    status: Literal["accepted", "proposed", "rejected", "gone"]
    text: str = ""


class MemoryUsedItemsOut(BaseModel):
    """What an answer used (``messages.memory_used``), resolved to the current text: the
    panel «Что я использовал». Profile blocks, recall and ops are on the message itself."""

    facts: list[UsedFactOut] = Field(default_factory=list)
    episodes: list[UsedEpisodeOut] = Field(default_factory=list)
    prefs: list[UsedPreferenceOut] = Field(default_factory=list)
    observations: list[UsedObservationOut] = Field(default_factory=list)


class AnswerUndoOut(BaseModel):
    undone: int = Field(description="How many of the answer's memory changes were undone.")
