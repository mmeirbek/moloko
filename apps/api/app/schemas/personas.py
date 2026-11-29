from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PersonaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    builtin: bool
    name: str
    emoji: str
    summary: str
    instructions: str
    is_default: bool
    voice: str = ""
    updated_at: datetime


class PersonaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    emoji: str = Field(default="", max_length=8)
    summary: str = Field(default="", max_length=200)
    # The limit is PERSONA_MAX_CHARS (checked by the service).
    instructions: str = Field(min_length=1, max_length=50_000)


class PersonaUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=60)
    emoji: str | None = Field(default=None, max_length=8)
    summary: str | None = Field(default=None, max_length=200)
    instructions: str | None = Field(default=None, min_length=1, max_length=50_000)
    is_default: bool | None = Field(default=None, description="The role new chats start with")
    voice: str | None = Field(default=None, max_length=40, description="Voice for reading aloud")
