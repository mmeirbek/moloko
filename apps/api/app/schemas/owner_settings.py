"""Settings → Background work: the owner's own values for switches that otherwise live in .env."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

ModelName = str | None


class ModelChoice(BaseModel):
    value: str = Field(description="The model used now, by name; empty = the fallback chain")
    server: str = Field(description="What the server's .env says")
    mine: bool = Field(description="True = the owner's choice, False = the server's value")


class SwitchChoice(BaseModel):
    value: bool
    server: bool
    mine: bool


class MinutesChoice(BaseModel):
    value: int
    server: int
    mine: bool
    min: int
    max: int


class ServerOnly(BaseModel):
    """Values only the server's .env changes, shown so the owner knows them."""

    backup_hour_utc: int
    workspace_task_ttl_days: int = Field(description="0 = task folders are kept")
    outreach_enabled: bool
    memory_learn_enabled: bool


class OwnerSettingsOut(BaseModel):
    models: dict[str, ModelChoice] = Field(description="Background job → its model")
    switches: dict[str, SwitchChoice]
    approval_ttl_minutes: MinutesChoice
    allow_paid_api_keys: SwitchChoice = Field(
        description="server = .env's ceiling: when false, the owner cannot turn paid keys on"
    )
    server_only: ServerOnly


class OwnerSettingsIn(BaseModel):
    """Only the fields sent change; null = back to the server's value."""

    model_config = ConfigDict(extra="forbid")

    chat_summary_model: ModelName = Field(None, max_length=200)
    memory_learn_model: ModelName = Field(None, max_length=200)
    memory_sleep_model: ModelName = Field(None, max_length=200)
    projects_model: ModelName = Field(None, max_length=200)
    outreach_model: ModelName = Field(None, max_length=200)
    chess_coach_model: ModelName = Field(None, max_length=200)
    chess_review_model: ModelName = Field(None, max_length=200)
    video_script_model: ModelName = Field(None, max_length=200)
    chat_voice_model: ModelName = Field(None, max_length=200)
    chat_auto_handoff: bool | None = None
    projects_auto_enabled: bool | None = None
    chat_recall_enabled: bool | None = None
    chat_github_tools: bool | None = None
    memory_episodes: bool | None = None
    profile_enabled: bool | None = None
    chess_coach_enabled: bool | None = None
    chess_review_enabled: bool | None = None
    approval_ttl_minutes: int | None = Field(None, ge=5, le=7 * 24 * 60)
    allow_paid_api_keys: bool | None = None
