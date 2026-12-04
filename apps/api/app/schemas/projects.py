from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ItemKind = Literal["chat", "task"]


def _name(value: str | None) -> str | None:
    if value is None:
        return None
    name = " ".join(value.split())
    if not name:
        raise ValueError("The name is empty.")
    return name


class WorkProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    created_by: str = Field(description='"moloko" (sorted by itself) or "owner"')
    chats: int = Field(0, description="How many chats are in it")
    tasks: int = Field(0, description="How many top-level tasks are in it")
    created_at: datetime
    updated_at: datetime


class WorkProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)

    _clean = field_validator("name")(_name)


class WorkProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)

    _clean = field_validator("name")(_name)


class WorkProjectMerge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    into: uuid.UUID = Field(description="The project that keeps the chats; this one is removed")


class PlacementUpdate(BaseModel):
    """Star a chat or task, or move it to a project (null = no project)."""

    model_config = ConfigDict(extra="forbid")

    starred: bool | None = None
    project_id: uuid.UUID | None = None


class PlacementOut(BaseModel):
    kind: ItemKind
    id: uuid.UUID
    project_id: uuid.UUID | None
    starred_at: datetime | None
