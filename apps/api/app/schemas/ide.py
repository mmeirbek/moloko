from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TokenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class TokenCreated(TokenOut):
    token: str = Field(description="Shown once — copy it now")


class TokenCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)


class SkillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    body: str
    source: str
    source_ref: str | None
    enabled: bool
    updated_at: datetime


class SkillImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    markdown: str = Field(min_length=1, max_length=60_000, description="A SKILL.md file")
    source_ref: str | None = Field(default=None, max_length=300)


class SkillUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(default=None, min_length=1, max_length=500)
    body: str | None = Field(default=None, min_length=1, max_length=40_000)
    enabled: bool | None = None


class SkillDraft(BaseModel):
    markdown: str


class IdeSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=8, ge=1, le=20)


class IdeHit(BaseModel):
    type: str
    title: str
    snippet: str
    at: datetime | None


class IdeRemember(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=4000)
    project: str | None = Field(default=None, max_length=100, description="A project note")


class IdeSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transcript: str = Field(min_length=1, max_length=60_000, description="The end of a session")
    project: str | None = Field(default=None, max_length=100)


class IdeAsk(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=8000)


class IdeAnswer(BaseModel):
    answer: str


class IdeTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20_000)


class IdeTaskOut(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    result: str | None
    url: str


class IdeContext(BaseModel):
    profile: str
    facts: list[str]
    skills: list[str]
