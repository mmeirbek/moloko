from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProfileBlockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str = Field(description="about | goals | projects | skills | help_style")
    label: str
    content: str
    locked: bool
    revision: int
    updated_by: str = Field(description="user | agent | moloko")
    updated_at: datetime


class ProfileOut(BaseModel):
    enabled: bool
    max_chars: int
    blocks: list[ProfileBlockOut]
    last_consolidated_at: datetime | None = None


class ProfileBlockUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str | None = Field(default=None, max_length=10_000)
    locked: bool | None = None


class ProfileRevisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    revision: int
    content: str
    changed_by: str
    created_at: datetime


class ProfileRestore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(ge=1)
