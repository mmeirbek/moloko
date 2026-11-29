"""Roles moloko can take in a chat (Sprint 13; the "soul card" idea from airi, our own code):
friend, mentor, teacher, coach, code reviewer, and the owner's own. A persona's text is the
owner's instruction (it goes into the instruction part of the prompt, unlike memory)."""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class Persona(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "personas"
    __table_args__ = (UniqueConstraint("user_id", "key"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Built-ins: friend | mentor | teacher | coach | reviewer; the owner's own: custom-<hex>.
    key: Mapped[str] = mapped_column(String(40))
    builtin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    name: Mapped[str] = mapped_column(String(60))
    emoji: Mapped[str] = mapped_column(String(8), default="", server_default="")
    summary: Mapped[str] = mapped_column(String(200), default="", server_default="")
    # Tone, values, what it never does, example replies — written by the owner (or ours).
    instructions: Mapped[str] = mapped_column(Text)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Sprint 15: the voice when answers are read aloud (the provider's voice name; "" = the
    # server's TTS_PROVIDER_VOICE).
    voice: Mapped[str] = mapped_column(String(40), default="", server_default="")
