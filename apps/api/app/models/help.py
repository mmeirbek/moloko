"""How the owner likes to be helped (memory v3, PR 6): 👍/👎 on answers, and the readable rules
moloko learned from them and from the owner's words (``app/memory/help.py``)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class MessageFeedback(UUIDPrimaryKey, Timestamps, Base):
    """The owner's 👍/👎 on one answer. Never a reward or a ranking signal: only evidence for
    a readable rule the owner can see and veto."""

    __tablename__ = "message_feedback"
    __table_args__ = (
        CheckConstraint("rating IN (-1, 1)", name="rating"),
        Index("ix_message_feedback_user_created", "user_id", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), unique=True
    )
    rating: Mapped[int] = mapped_column(SmallInteger)  # -1 | 1
    # Fixed chips (app.memory.help.REASONS).
    reasons: Mapped[list[str]] = mapped_column(ARRAY(String(16)), server_default="{}")
    note: Mapped[str | None] = mapped_column(Text)
    # The scope the answer was given in (code, chess, a persona key…), for evidence counting.
    scope: Mapped[str] = mapped_column(String(32), server_default="all")


class HelpPreference(UUIDPrimaryKey, Timestamps, Base):
    """One rule about the FORM of moloko's help (length, format, tone, language, how proactive),
    never about what is true. ``active`` ones are in every chat prompt (the ``help_style``
    profile block); ``proposed`` ones wait for the owner; ``off`` = switched off or rejected
    (an ``off`` rule is never proposed again from the same signal)."""

    __tablename__ = "help_preferences"
    __table_args__ = (Index("ix_help_preferences_user_status", "user_id", "status"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(String(32), server_default="all")
    # owner | correction | feedback | ignored | sleep
    source: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))  # active | proposed | off
    evidence: Mapped[int] = mapped_column(Integer, server_default="1")
    # What it was learned from when it came from a signal (a feedback chip such as
    # ``too_long``, an outreach kind…): the same signal adds evidence instead of a duplicate.
    signal: Mapped[str | None] = mapped_column(String(32))
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    valid_to: Mapped[datetime | None]
