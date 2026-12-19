from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.tasks import RunOut, TaskOut


class AgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    agent_type: str
    runtime: str = Field(
        description="claude_code | codex for the owner's two agents; older (archived) agents "
        "have native / orchestrator."
    )
    model_config_id: uuid.UUID | None = Field(
        description="The model it works with; null = the first enabled model of its CLI."
    )
    autonomy_level: str
    allowed_tools: list[str]
    permissions: dict[str, Any] = Field(
        description="Per-tool rules and the owner's standing approvals (tools/standing.py)."
    )
    status: str
    paused_from: str | None
    current_task_id: uuid.UUID | None
    archived_at: datetime | None
    full_access: bool
    created_at: datetime
    updated_at: datetime


class MemorySettings(BaseModel):
    """How much saved memory an agent sees (spec 17), read from ``agents.memory_settings``.
    Defaults apply to ``{}``."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    include_shared: bool = True  # shared ``user`` memories about the owner
    # Shared notes of these projects are included too.
    projects: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        default_factory=list, max_length=20
    )
    # At most MEMORY_CONTEXT_MAX_CHARS; None = the global limit.
    max_context_chars: int | None = Field(default=None, ge=200, le=200_000)


class AgentModelUpdate(BaseModel):
    """Body of ``PATCH /agents/{id}``: the only thing the owner chooses for an agent."""

    model_config = ConfigDict(extra="forbid")

    model_config_id: uuid.UUID | None = Field(
        description="One of the agent's CLI models; null = the first enabled one."
    )


class AgentRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: uuid.UUID | None = None  # run an existing (created) task …
    title: str | None = Field(default=None, min_length=1, max_length=200)  # … or a new one
    description: str = Field(default="", max_length=50_000)


class StartedRun(BaseModel):
    task: TaskOut
    run: RunOut | None = Field(
        description="The run; null while the task waits in line for its busy agent "
        "(it starts by itself when the agent is free)."
    )
