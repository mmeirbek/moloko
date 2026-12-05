from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    model_config_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    last_message_at: datetime
    # Set when older messages are condensed into a summary the model gets (the text itself:
    # GET /chats/{id}/summary). NULL = no summary (or summaries are turned off).
    summary_updated_at: datetime | None = None
    summary_messages: int = 0
    learn_memory: bool = True
    persona_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = Field(default=None, description="The chat's project (#128)")
    starred_at: datetime | None = Field(default=None, description="In the favourites since")


class ConversationSummaryOut(BaseModel):
    """The rolling summary of a chat's older messages, as the model gets it."""

    summary: str | None
    summary_messages: int
    summary_upto_at: datetime | None
    summary_updated_at: datetime | None


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    model_config_id: uuid.UUID | None = None
    persona_id: uuid.UUID | None = Field(
        default=None, description="The chat's role; unset = the default role, null = none"
    )


class ConversationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    model_config_id: uuid.UUID | None = None
    learn_memory: bool | None = Field(
        default=None, description="moloko learns facts about you from this chat"
    )
    persona_id: uuid.UUID | None = Field(default=None, description="The chat's role; null = none")


class AttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    content_type: str
    size: int
    kind: str = "text"  # text | image | pdf | file (any other type: stored, described)
    pages: int | None = None
    created_at: datetime


class RecalledSourceOut(BaseModel):
    """An earlier chat, task or memory that recall gave the model for this answer."""

    type: str  # a search source type: memory | attachment | task | conversation | …
    id: uuid.UUID
    title: str
    date: datetime | None = None
    conversation_id: uuid.UUID | None = None
    agent_id: uuid.UUID | None = None
    n: int | None = Field(
        default=None, description="Its number in the prompt, after the facts' (cited as [n])"
    )


class MemoryFactUsedOut(BaseModel):
    id: uuid.UUID
    n: int  # the number the fact carried in this answer's prompt


class MemoryEpisodeUsedOut(BaseModel):
    id: uuid.UUID
    n: int  # the number the episode carried in this answer's prompt


class MemoryOpOut(BaseModel):
    """What the chat did with memory while writing this answer (chat memory tools)."""

    op: str  # search | remember | correct | forget
    title: str  # the fact's title, or what was searched for
    id: uuid.UUID | None = None  # the memory_ops row (not for search)
    undo: uuid.UUID | None = Field(
        default=None, description="POST /memories/{undo}/undo reverts this change"
    )
    undone: bool = False


class MemoryUsedOut(BaseModel):
    """Everything memory gave the model for this answer."""

    facts: list[MemoryFactUsedOut] = Field(default_factory=list)
    profile: list[str] = Field(default_factory=list)  # profile block keys
    episodes: list[MemoryEpisodeUsedOut] = Field(default_factory=list)
    prefs: list[dict[str, Any]] = Field(default_factory=list)
    observations: list[dict[str, Any]] = Field(default_factory=list)  # accepted patterns
    recall: list[RecalledSourceOut] = Field(default_factory=list)
    ops: list[MemoryOpOut] = Field(default_factory=list)


class MessageFeedbackOut(BaseModel):
    """The owner's 👍/👎 on an answer (PUT /messages/{id}/feedback)."""

    model_config = ConfigDict(from_attributes=True)

    rating: int
    reasons: list[str] = Field(default_factory=list)
    note: str | None = None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    status: str
    model_config_id: uuid.UUID | None
    provider_kind: str | None
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: Decimal | None
    error_code: str | None
    error_message: str | None
    error_id: str | None
    agent_run_id: uuid.UUID | None
    # Voice mode: "greet" / "nudge" when moloko spoke first; None = an ordinary message.
    initiative: Literal["greet", "nudge"] | None = None
    created_at: datetime
    completed_at: datetime | None
    attachments: list[AttachmentOut] = Field(default_factory=list)
    recalled_sources: list[RecalledSourceOut] = Field(default_factory=list)
    memory_used: MemoryUsedOut | None = None  # None: older answers, not a chat answer
    feedback: MessageFeedbackOut | None = None  # the owner's 👍/👎 on this answer

    @field_validator("recalled_sources", mode="before")
    @classmethod
    def _none_is_empty(cls, value: Any) -> Any:
        return [] if value is None else value


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=32_000)
    model_config_id: uuid.UUID | None = None
    # Uploaded first via POST /chats/{id}/attachments. Any number (CHAT_ATTACHMENTS_PER_MESSAGE
    # may set a limit; 0 = none).
    attachment_ids: list[uuid.UUID] = Field(default_factory=list)
    # Voice mode (issue #104): the answer marks its feeling; the tags are stripped by the
    # server and streamed as `message.emotion` events, never kept in the text.
    emotion_tags: bool = False
    # Voice mode: a spoken answer — short, its first sentence early, from the voice model
    # (CHAT_VOICE_MODEL when no model is given); the chat's own model stays as it was.
    voice: bool = False


class SpeakFirstIn(BaseModel):
    """Voice mode: moloko speaks without a question — a greeting when the conversation opens,
    or one short follow-up after the owner stayed silent."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["greet", "nudge"]
    model_config_id: uuid.UUID | None = None
    emotion_tags: bool = False


class VoiceWarmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_config_id: uuid.UUID | None = None


class VoiceWarmOut(BaseModel):
    """The model voice mode will use; ``warmed``: the provider got ready ahead (Claude Code)."""

    provider_kind: str
    model: str
    warmed: bool


class CancelResult(BaseModel):
    cancelled: bool
