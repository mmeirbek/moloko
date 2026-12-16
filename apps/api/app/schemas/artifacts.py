from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ArtifactKind = Literal["html", "markdown", "svg"]


class ArtifactVersionInfo(BaseModel):
    """One version, without its content: what made it and when."""

    model_config = ConfigDict(from_attributes=True)

    version: int
    note: str
    agent_id: uuid.UUID | None
    task_id: uuid.UUID | None
    run_id: uuid.UUID | None
    conversation_id: uuid.UUID | None
    message_id: uuid.UUID | None
    created_at: datetime


class ArtifactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    kind: ArtifactKind
    version: int = Field(description="The newest version's number")
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime
    versions: list[ArtifactVersionInfo] = Field(
        default_factory=list, description="Every version, oldest first"
    )


class ArtifactVersionOut(ArtifactVersionInfo):
    """A version with its content. Agent-written and untrusted: show html and svg only through
    GET …/versions/{version}/view in a sandboxed frame, markdown without raw HTML."""

    artifact_id: uuid.UUID
    content: str
