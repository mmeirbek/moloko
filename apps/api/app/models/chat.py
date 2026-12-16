from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class Conversation(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_user_last_message", "user_id", "last_message_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    model_config_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("model_configs.id", ondelete="SET NULL")
    )
    last_message_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Rolling summary of the messages that no longer fit into the model's context
    # (services/chat_memory.py). It covers every completed message up to and including
    # `summary_upto_message_id` (created at `summary_upto_at`); the model gets it as data.
    summary: Mapped[str | None] = mapped_column(Text)
    summary_upto_message_id: Mapped[uuid.UUID | None]
    summary_upto_at: Mapped[datetime | None]
    summary_messages: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    summary_updated_at: Mapped[datetime | None]
    # Sprint 11: moloko learns facts about the owner from this chat's messages (owner can
    # switch it off per chat).
    learn_memory: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # The newest owner message moloko already reflected on (memory/learn.py).
    memory_learned_upto_at: Mapped[datetime | None]
    # Projects and favourites (#128): one project per chat; moloko checks a chat once
    # (``project_checked_at``) and never again, so the owner's manual move wins.
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    project_checked_at: Mapped[datetime | None]
    starred_at: Mapped[datetime | None]
    # Sprint 13: the role moloko takes in this chat (NULL = none).
    persona_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("personas.id", ondelete="SET NULL")
    )


class Message(UUIDPrimaryKey, Timestamps, Base):
    """A chat message. Assistant messages move streaming → completed | failed | cancelled;
    an error is never stored as a completed message (spec invariant 10)."""

    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_conversation_created", "conversation_id", "created_at"),)

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(16))  # user | assistant
    content: Mapped[str] = mapped_column(Text, server_default="")
    status: Mapped[str] = mapped_column(String(16))  # streaming | completed | failed | cancelled
    model_config_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("model_configs.id", ondelete="SET NULL")
    )
    provider_kind: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(128))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(500))
    error_id: Mapped[str | None] = mapped_column(String(64))
    agent_run_id: Mapped[uuid.UUID | None]  # set when the message hands off to agents (Sprint 4)
    # Assistant answers: which earlier chats / tasks / memories recall gave the model
    # (list of {type, id, title, date, conversation_id, agent_id}); NULL = none.
    recalled_sources: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    # Assistant answers: everything memory gave the prompt — facts with the number they were
    # shown under, profile blocks, recall (memory.context.OwnerContext.used); NULL = older
    # answers and messages that are not chat answers.
    memory_used: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Voice mode: moloko spoke first, not in answer to a question — "greet" when the
    # conversation opened, "nudge" after the owner stayed silent; NULL = an ordinary message.
    initiative: Mapped[str | None] = mapped_column(String(16))
    # Which process writes a streaming answer ("api" or "worker" — Telegram answers): each
    # one's startup marks only its own leftovers interrupted, never the other's live answer.
    # NULL = rows from before 0054 (the API's).
    generator: Mapped[str | None] = mapped_column(String(16))
    completed_at: Mapped[datetime | None]


class Attachment(UUIDPrimaryKey, Timestamps, Base):
    """A file attached to a chat message (spec 19): any type, any size. The original is on
    disk under FILE_STORAGE_ROOT (``storage_path``; backed up with the workspaces); this
    row is the source of truth for it and keeps the text the model and search use.
    Rows from before 0014a keep their bytes in ``data``. Everything from a file is given
    to the model fenced as untrusted data."""

    __tablename__ = "attachments"
    __table_args__ = (Index("ix_attachments_conversation", "conversation_id", "created_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )  # NULL until sent with a message
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    # Decoded text / PDF text, at most CHAT_ATTACHMENT_TEXT_MAX_CHARS (image, other: "").
    text: Mapped[str] = mapped_column(Text, deferred=True)
    kind: Mapped[str] = mapped_column(String(8), server_default="text")  # text|image|pdf|file
    data: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)  # before 0014a
    pages: Mapped[int | None] = mapped_column(Integer)  # PDF page count
    storage_path: Mapped[str | None] = mapped_column(String(255))  # relative to the root
    model_path: Mapped[str | None] = mapped_column(String(255))  # picture shown to the model
    text_chars: Mapped[int | None] = mapped_column(BigInteger)  # the whole text's length
    note: Mapped[str | None] = mapped_column(String(300))  # e.g. "pages 1-40 of 300 read"
