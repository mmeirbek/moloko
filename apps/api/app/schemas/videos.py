"""Video studio (#68): projects, scenes, assets, renders, posts."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProjectStatus = Literal["idea", "scripted", "ready", "posted", "archived"]
VoiceMode = Literal["own", "tts", "none"]
RenderStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
Platform = Literal["tiktok", "youtube", "instagram"]
UploadKind = Literal["voice", "clip", "image"]


class Scene(BaseModel):
    """One scene: what the owner says, the big text on screen, and what is shown."""

    model_config = ConfigDict(extra="forbid")

    say: str = Field(default="", max_length=4000)
    on_screen: str = Field(default="", max_length=200)
    visual_query: str = Field(default="", max_length=200, description="Stock search, English")
    asset_id: uuid.UUID | None = Field(default=None, description="The owner's clip or a stock clip")


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    idea: str = Field(default="", max_length=4000)
    language: str = Field(default="ru", pattern=r"^[a-z]{2}$")
    planned_for: datetime | None = None


class ProjectUpdate(BaseModel):
    """Only the fields sent change; ``scenes`` replaces the whole script."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    idea: str | None = Field(default=None, max_length=4000)
    hook: str | None = Field(default=None, max_length=200)
    scenes: list[Scene] | None = None
    voice_mode: VoiceMode | None = None
    status: ProjectStatus | None = None
    planned_for: datetime | None = None
    clear_planned_for: bool = False
    notes: str | None = Field(default=None, max_length=4000)


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None
    kind: str
    source: str
    source_url: str | None
    author: str | None
    licence: str | None
    attribution: str | None
    filename: str
    content_type: str
    bytes: int
    duration_s: float | None
    width: int | None
    height: int | None
    created_at: datetime


class RenderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    status: RenderStatus
    step: str
    progress: int | None = None
    output_asset_id: uuid.UUID | None
    poster_asset_id: uuid.UUID | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    duration_s: float | None = None
    captions_approx: bool = Field(
        False, description="Captions were spread over the voice: speech recognition did not answer"
    )


class PostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    render_id: uuid.UUID | None
    platform: Platform
    url: str
    posted_at: datetime


class ProjectSummary(BaseModel):
    """A card on the list page."""

    id: uuid.UUID
    title: str
    status: ProjectStatus
    hook: str
    planned_for: datetime | None
    updated_at: datetime
    poster_asset_id: uuid.UUID | None
    render_status: RenderStatus | None


class ProjectOut(BaseModel):
    id: uuid.UUID
    title: str
    status: ProjectStatus
    language: str
    idea: str
    hook: str
    scenes: list[Scene]
    voice_mode: VoiceMode
    voice: AssetOut | None
    planned_for: datetime | None
    notes: str
    created_at: datetime
    updated_at: datetime
    latest_render: RenderOut | None
    assets: list[AssetOut]
    posts: list[PostOut]
    estimated_seconds: float


class PostCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: Platform
    url: str = Field(default="", max_length=1000)
    render_id: uuid.UUID | None = None


class StockItem(BaseModel):
    provider: Literal["pexels", "pixabay"]
    id: str
    preview_url: str
    page_url: str
    author: str
    width: int
    height: int
    duration_s: float


class StockPick(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=100)
    provider: Literal["pexels", "pixabay"]
    clip_id: str = Field(min_length=1, max_length=40)
    scene: int | None = Field(default=None, ge=0, description="Put it on this scene (0-based)")


class StudioStatus(BaseModel):
    """What the video studio can do on this server right now."""

    render: bool
    stock_providers: list[str]
    word_timing: bool = Field(
        description="Speech recognition answers now: captions follow the spoken words. False = "
        "it is off (compose profile `video`) or not ready, captions are spread over the voice"
    )
    max_upload_bytes: int
