"""moloko inside the IDE (Sprint 17): personal access tokens for the MCP bridge and hooks, and
skills (agentskills.io SKILL.md format) the owner's agents can read."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class AccessToken(UUIDPrimaryKey, Timestamps, Base):
    """Only a SHA-256 of the token is stored; the token is shown once when created."""

    __tablename__ = "access_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    prefix: Mapped[str] = mapped_column(String(16))  # "mlk_abcd" — to recognise it in the list
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    last_used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class Skill(UUIDPrimaryKey, Timestamps, Base):
    """A reusable how-to for agents. Its text is the owner's (or an approved import's)
    instruction, read by agents on demand with ``skill_read``."""

    __tablename__ = "skills"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(64))  # kebab-case, like SKILL.md "name"
    description: Mapped[str] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16))  # manual | import | task
    source_ref: Mapped[str | None] = mapped_column(String(300))  # URL or task id
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
