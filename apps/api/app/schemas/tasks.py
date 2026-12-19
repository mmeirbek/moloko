from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_id: uuid.UUID
    task_id: uuid.UUID
    parent_run_id: uuid.UUID | None
    status: str
    phase: str | None
    plan: dict[str, Any] | None
    steps: int
    usage: dict[str, Any]
    result: str | None
    error_code: str | None
    error_message: str | None
    error_id: str | None
    conversation_id: uuid.UUID | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class TurnOut(BaseModel):
    """One turn of a run (sprint 22): a model call, or one turn of an agent CLI."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_id: uuid.UUID
    task_id: uuid.UUID
    ordinal: int
    kind: str
    status: str
    step: int | None
    input: list[dict[str, Any]]
    output: str
    tool_calls: list[dict[str, Any]]
    items: list[dict[str, Any]]
    model: str | None
    usage: dict[str, Any]
    cost_usd: float | None
    error_code: str | None
    started_at: datetime | None
    finished_at: datetime | None


class TaskCostOut(BaseModel):
    cost_usd: Decimal = Field(description="What the task's run cost so far (the usage ledger).")


class CheckpointOut(BaseModel):
    """A git snapshot of the task's workspace (sprint 22)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    task_id: uuid.UUID | None
    run_id: uuid.UUID | None
    turn_id: uuid.UUID | None
    kind: str
    commit_sha: str
    parent_sha: str | None
    files_changed: int
    additions: int
    deletions: int
    created_at: datetime


class CheckpointFileOut(BaseModel):
    path: str
    status: Literal["A", "M", "D", "T"] | str
    additions: int | None = Field(description="None: a binary file")
    deletions: int | None


class CheckpointPatchOut(BaseModel):
    path: str
    patch: str
    truncated: bool


class ChecklistItem(BaseModel):
    """One line of the plan an agent keeps while it works (services/task_plan.py)."""

    text: str
    status: Literal["pending", "in_progress", "done"]


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str
    task_type: str
    status: str
    priority: int
    deadline: datetime | None
    agent_id: uuid.UUID | None
    run_id: uuid.UUID | None
    parent_task_id: uuid.UUID | None
    attempt: int
    retry_of_id: uuid.UUID | None
    depends_on: list[str]
    progress: int
    checklist: list[ChecklistItem] = Field(default_factory=list)
    result: str | None
    status_reason: str | None
    error_code: str | None
    error_message: str | None
    error_id: str | None
    created_by: str
    # A "consult" task (agent_ask): the agent that asked; parent_task_id is its task.
    requested_by_agent_id: uuid.UUID | None = None
    extra: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    project_id: uuid.UUID | None = None  # #128: its project (a chat's task: the chat's)
    starred_at: datetime | None = None  # in the favourites since


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=50_000)
    agent_id: uuid.UUID | None = None
    priority: int = Field(default=0, ge=-1, le=1)
    deadline: datetime | None = None
    start: bool = True  # start right away when an agent is assigned
    # Files the owner attached in the chat (uploaded there): copied into the task's inbox/;
    # its pictures go to the agent's model as images.
    attachment_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=50_000)
    agent_id: uuid.UUID | None = None
    priority: int | None = Field(default=None, ge=-1, le=1)
    deadline: datetime | None = None


TaskFilter = Literal["all", "active", "completed", "failed", "cancelled"]


class EventOut(BaseModel):
    id: uuid.UUID
    seq: int
    type: str
    version: int
    timestamp: datetime
    agent_id: uuid.UUID | None
    task_id: uuid.UUID | None
    run_id: uuid.UUID | None
    payload: dict[str, Any]


class TaskDetail(BaseModel):
    task: TaskOut
    subtasks: list[TaskOut]
    run: RunOut | None = None


class BackupFile(BaseModel):
    name: str
    kind: str
    bytes: int
    at: datetime


class OffsiteAttempt(BaseModel):
    """The last try to send a backup off-site (infrastructure/backup/offsite.sh)."""

    ok: bool
    at: datetime | None = None
    error_code: str | None = None  # no_repository, wrong_password, disk_missing, failed, …
    error: str | None = None  # restic's last message (English, no secrets)


class OffsiteCopy(BaseModel):
    """The last good off-site copy: one restic snapshot of one local backup set."""

    at: datetime
    snapshot: str
    source: str | None = None  # the local dump it holds
    source_at: datetime | None = None
    bytes: int | None = None  # size of the backup set
    added_bytes: int | None = None  # new data uploaded (after deduplication + compression)
    stored_bytes: int | None = None  # the whole repository
    snapshots: int | None = None  # copies kept


class OffsiteCheck(BaseModel):
    """The last `restic check --read-data-subset`."""

    ok: bool
    at: datetime | None = None
    subset: str | None = None
    error_code: str | None = None
    detail: str | None = None


class OffsiteDrill(BaseModel):
    """The last restore drill from the off-site copy into a scratch database."""

    ok: bool
    at: datetime | None = None
    snapshot: str | None = None
    same_as_local: bool | None = None  # the restored dump equals the local one
    error_code: str | None = None
    detail: str | None = None


class OffsiteStatus(BaseModel):
    enabled: bool
    kind: str | None = None  # s3, sftp, rest, disk, …
    repository: str | None = None  # where to (never with credentials)
    keep_daily: int | None = None
    keep_weekly: int | None = None
    keep_monthly: int | None = None
    check_days: int | None = None
    drill_days: int | None = None
    last_attempt: OffsiteAttempt | None = None
    last_copy: OffsiteCopy | None = None
    age_hours: float | None = None  # since the last good copy
    check: OffsiteCheck | None = None
    drill: OffsiteDrill | None = None


class BackupsStatus(BaseModel):
    configured: bool
    last: dict[str, Any] | None
    age_hours: float | None
    drill: dict[str, Any] | None
    files: list[BackupFile]
    same_disk_as_data: bool | None
    offsite: OffsiteStatus


class DiskStatus(BaseModel):
    path: str
    total_bytes: int
    free_bytes: int
    free_percent: float
    low: bool


class StorageStatus(BaseModel):
    backups: BackupsStatus
    disks: list[DiskStatus]
    warnings: list[str]


class SystemLimits(BaseModel):
    max_steps_per_run: int
    run_timeout_seconds: int
    max_active_parts_per_run: int
    orchestrator_max_new_agents: int
    memory_context_max_chars: int
    memory_entry_max_chars: int


class SystemState(BaseModel):
    engine_stopped: bool
    active_tasks: int


class StopAllResult(BaseModel):
    cancelled_tasks: int


class AgentMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    run_id: uuid.UUID
    sender_agent_id: uuid.UUID
    receiver_agent_id: uuid.UUID
    task_id: uuid.UUID | None
    message_type: str
    content: dict[str, Any]
    status: str


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=50_000)
    # Files the owner attached in the chat (uploaded there): copied into the task's inbox/;
    # its pictures go to the agent's model as images.
    attachment_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)


class RunTree(BaseModel):
    run: RunOut
    task: TaskOut
    team: list[Any] = Field(default_factory=list)  # AgentOut: the agents doing the parts
    subtasks: list[TaskOut]
    messages: list[AgentMessageOut]


class HandoffRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=32_000)
    # Files the owner attached in the chat (uploaded there): copied into the task's inbox/;
    # its pictures go to the agent's model as images.
    attachment_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    # «@Кодер …»: that agent does it in this chat (none: the Orchestrator).
    agent_id: uuid.UUID | None = None


class TaskContinue(BaseModel):
    """Continue a finished task (POST /tasks/{id}/continue): a failed / cancelled one from
    where it stopped, or a completed one with the owner's reply to its result."""

    model_config = ConfigDict(extra="forbid")

    # The owner's own words: what to do differently (optional), or — after a result — the
    # reply in the task's chat (required then).
    instruction: str | None = Field(default=None, max_length=4000)
    # Pictures already sent to the task (POST /tasks/{id}/files; their inbox/ paths): they
    # go to the agent's model as images with this message. The text names the files.
    pictures: list[str] = Field(default_factory=list, max_length=100)


class TaskOwnerMessage(BaseModel):
    """A message from the owner to the agent while it works (POST /tasks/{id}/message)."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=4000)
    # Pictures already sent to the task (POST /tasks/{id}/files; their inbox/ paths): they
    # go to the agent's model as images with this message. The text names the files.
    pictures: list[str] = Field(default_factory=list, max_length=100)


class TaskFileOut(BaseModel):
    """A file the owner sent to the task (POST /tasks/{id}/files): saved in the task's
    workspace, where its agents read it."""

    path: str  # relative to the workspace, e.g. "inbox/photo.png"
    filename: str
    size: int
    content_type: str
