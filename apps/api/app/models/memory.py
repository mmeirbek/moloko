from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class Memory(UUIDPrimaryKey, Timestamps, Base):
    """A structured memory record (spec 17). Plain rows, no vectors.

    ``agent_id`` NULL = shared (``user`` facts, ``project`` notes). Memory is always put
    into prompts fenced as data, never as instructions.
    """

    __tablename__ = "memories"
    __table_args__ = (Index("ix_memories_user_agent", "user_id", "agent_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    memory_type: Mapped[str] = mapped_column(String(24))
    project: Mapped[str | None] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    pinned: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # "don't mention": still known (memory_search finds it), but never put into a prompt by
    # itself — not in the fact list, recall, the profile or check-ins (memory/context.py).
    mention: Mapped[bool] = mapped_column(Boolean, server_default="true")
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
    created_by: Mapped[str] = mapped_column(String(16))  # user | agent | system | learned | chat
    # Time validity (Sprint 11, Graphiti idea): a fact that stopped being true is closed
    # (valid_to set) instead of deleted, so "what was true then" stays answerable. Prompts
    # and search see only current facts (valid_to IS NULL).
    valid_from: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )
    valid_to: Mapped[datetime | None]
    superseded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("memories.id", ondelete="SET NULL")
    )
    # A fact learned automatically: the owner's message it came from (shown in the UI).
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    # When a chat answer last had it in its prompt (``messages.memory_used``): the tidy-up
    # closes old facts nobody uses. Setting it never changes ``updated_at``.
    last_used_at: Mapped[datetime | None]


class MemoryRevision(UUIDPrimaryKey, Base):
    """Change history: one row per saved version of a memory (spec 17)."""

    __tablename__ = "memory_revisions"
    __table_args__ = (UniqueConstraint("memory_id", "revision"),)

    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )
    # The (memory_id, revision) unique constraint also serves lookups by memory.
    memory_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("memories.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    revision: Mapped[int] = mapped_column(Integer)
    memory_type: Mapped[str] = mapped_column(String(24))
    agent_id: Mapped[uuid.UUID | None]
    project: Mapped[str | None] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    pinned: Mapped[bool] = mapped_column(Boolean)
    changed_by: Mapped[str] = mapped_column(String(16))


class MemoryOp(UUIDPrimaryKey, Base):
    """A change the chat made to memory mid-answer (app/memory/chat_tools.py): what it touched
    and in which answer, so the owner can see and undo it. The owner's words it quoted are
    kept only as a hash."""

    __tablename__ = "memory_ops"
    __table_args__ = (
        Index("ix_memory_ops_message_id", "message_id"),
        Index("ix_memory_ops_memory_id", "memory_id"),
        Index("ix_memory_ops_new_memory_id", "new_memory_id"),
    )

    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(UTC), server_default=func.now()
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL")
    )
    # The answer that made the change (set after the fact for a Telegram answer).
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    op: Mapped[str] = mapped_column(String(16))  # remember | correct | forget
    memory_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("memories.id", ondelete="SET NULL")
    )  # the fact corrected or forgotten
    new_memory_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("memories.id", ondelete="SET NULL")
    )  # the fact remembered, or the correction
    quote_hash: Mapped[str] = mapped_column(String(64))
    undone_at: Mapped[datetime | None]
