"""Skills (Sprint 17): reusable how-tos in the agentskills.io SKILL.md format that the owner's
agents read on demand with ``skill_read``."""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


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
