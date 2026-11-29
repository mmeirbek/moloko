"""The owner's profile (Sprint 12, Letta's "core memory" idea re-implemented): a few short
blocks that are always in the prompt, kept current by moloko and agents, editable and lockable
by the owner. Every change is a revision (``profile_block_revisions``)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class ProfileBlock(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "profile_blocks"
    __table_args__ = (UniqueConstraint("user_id", "key"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(32))  # app.memory.profile.BLOCKS
    content: Mapped[str] = mapped_column(Text, default="", server_default="")
    locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_by: Mapped[str] = mapped_column(String(16), default="moloko", server_default="moloko")


class ProfileBlockRevision(UUIDPrimaryKey, Base):
    __tablename__ = "profile_block_revisions"
    __table_args__ = (UniqueConstraint("block_id", "revision"),)

    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )
    block_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profile_blocks.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    revision: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    changed_by: Mapped[str] = mapped_column(String(16))  # user | agent | moloko
