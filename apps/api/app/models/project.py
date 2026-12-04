from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class Project(UUIDPrimaryKey, Timestamps, Base):
    """A project of the owner's (#128): chats and tasks about one thing, like ChatGPT's or
    Claude's projects. moloko creates them and sorts chats into them (services/project_sorter);
    the owner renames, merges, deletes and moves by hand. ``name`` is the same string as
    ``memories.project``: renaming and merging rewrite the memory too, so the two agree."""

    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, server_default="")
    created_by: Mapped[str] = mapped_column(String(16))  # moloko | owner
