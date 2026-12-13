"""Video studio (#68): vertical videos for TikTok / YouTube Shorts.

A project holds the idea and the script (scenes as JSONB); every file it uses — the owner's
recordings and clips, stock clips, synthesized voice, finished renders and posters — is a
``media_assets`` row with its licence and source, the bytes live in the media volume
(``MEDIA_ROOT``). A render is one run of the pipeline; its status changes write events.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class VideoProject(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "video_projects"
    __table_args__ = (Index("ix_video_projects_user_status", "user_id", "status"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    # idea · scripted · ready · posted · archived
    status: Mapped[str] = mapped_column(String(16), default="idea", server_default="idea")
    language: Mapped[str] = mapped_column(String(8), default="ru", server_default="ru")
    idea: Mapped[str] = mapped_column(Text, default="", server_default="")
    hook: Mapped[str] = mapped_column(String(200), default="", server_default="")
    # [{"say", "on_screen", "visual_query", "asset_id"}] — app/videos/script.py
    script: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    voice_mode: Mapped[str] = mapped_column(String(8), default="own", server_default="own")
    # The voice the next render uses (a media_assets row of this project; no FK: the asset
    # also points at the project, and a deleted voice simply means "none").
    voice_asset_id: Mapped[uuid.UUID | None]
    planned_for: Mapped[datetime | None]
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")


class MediaAsset(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "media_assets"
    __table_args__ = (Index("ix_media_assets_project_kind", "project_id", "kind"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("video_projects.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(16))  # voice · clip · image · render · poster
    source: Mapped[str] = mapped_column(String(16))  # own · pexels · pixabay · tts · render
    source_url: Mapped[str | None] = mapped_column(String(1000))
    author: Mapped[str | None] = mapped_column(String(200))
    licence: Mapped[str | None] = mapped_column(String(200))
    attribution: Mapped[str | None] = mapped_column(String(500))
    filename: Mapped[str] = mapped_column(String(200), default="", server_default="")
    content_type: Mapped[str] = mapped_column(String(100), default="", server_default="")
    path: Mapped[str] = mapped_column(String(500))  # relative to MEDIA_ROOT
    sha256: Mapped[str | None] = mapped_column(String(64))
    bytes: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    duration_s: Mapped[float | None] = mapped_column(Float)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    # Voice: {"words": [{"w", "s", "e"}], "words_for": <script hash>} once Whisper timed it.
    meta: Mapped[dict[str, Any]] = mapped_column(default=dict)


class VideoRender(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "video_renders"
    __table_args__ = (
        Index("ix_video_renders_project_created", "project_id", "created_at"),
        Index("ix_video_renders_status", "status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("video_projects.id", ondelete="CASCADE")
    )
    # queued · running · completed · failed · cancelled
    status: Mapped[str] = mapped_column(String(16), default="queued", server_default="queued")
    step: Mapped[str] = mapped_column(String(16), default="", server_default="")
    progress: Mapped[int | None]  # 0-100 of the ffmpeg step while it runs
    edl: Mapped[dict[str, Any]] = mapped_column(default=dict)
    output_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL")
    )
    poster_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL")
    )
    error: Mapped[str | None] = mapped_column(Text)
    timings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class VideoPost(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "video_posts"
    __table_args__ = (Index("ix_video_posts_project", "project_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("video_projects.id", ondelete="CASCADE")
    )
    render_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("video_renders.id", ondelete="SET NULL")
    )
    platform: Mapped[str] = mapped_column(String(16))  # tiktok · youtube · instagram
    url: Mapped[str] = mapped_column(String(1000), default="", server_default="")
    external_id: Mapped[str | None] = mapped_column(String(200))
    posted_at: Mapped[datetime]
    method: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")
    ai_label: Mapped[bool] = mapped_column(default=False, server_default="false")
