from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class Episode(UUIDPrimaryKey, Timestamps, Base):
    """Something that happened in the owner's life (Memory v3): what, when, what they felt
    and how it ended. Learned in the same reflection call as facts, or edited by the owner.

    ``feeling`` holds the owner's own words and is never inferred; ``valence`` (-2..2) only
    accompanies a stated feeling. ``private`` is reserved for a private mode.
    """

    __tablename__ = "episodes"
    __table_args__ = (
        Index("ix_episodes_user_happened", "user_id", "happened_at"),
        CheckConstraint("status IN ('open', 'closed')", name="status"),
        CheckConstraint("valence BETWEEN -2 AND 2", name="valence"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200))
    what: Mapped[str] = mapped_column(Text)
    happened_at: Mapped[date] = mapped_column(Date)
    happened_until: Mapped[date | None] = mapped_column(Date)
    feeling: Mapped[str | None] = mapped_column(Text)
    valence: Mapped[int | None] = mapped_column(SmallInteger)
    outcome: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(8), server_default="open")  # open | closed
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'::text[]")
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    created_by: Mapped[str] = mapped_column(String(16))  # user | learned
    valid_to: Mapped[datetime | None]
    private: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
