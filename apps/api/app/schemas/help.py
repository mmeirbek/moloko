from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Reason = Literal["too_long", "too_short", "wrong", "tone", "pushy", "off_topic", "good_format"]
Status = Literal["active", "proposed", "off"]


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: Literal[-1, 1]
    reasons: list[Reason] = Field(
        default_factory=list,
        max_length=7,
        description="good_format goes with 👍, the others with 👎",
    )
    note: str | None = Field(
        default=None,
        max_length=2000,
        description="What to do next time; a note that states a rule becomes an active one",
    )


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    message_id: uuid.UUID
    rating: int
    reasons: list[str]
    note: str | None
    scope: str
    created_at: datetime
    updated_at: datetime


class HelpPreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    text: str
    scope: str = Field(description="all | code | chess | video | feelings | a role's key")
    source: str = Field(description="owner | correction | feedback | ignored | sleep")
    status: str = Field(description="active | proposed | off")
    evidence: int
    signal: str | None
    source_message_id: uuid.UUID | None
    # The chat of source_message_id, for a link to it.
    source_conversation_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class FeedbackResult(BaseModel):
    feedback: FeedbackOut
    # The rule the note became, if it states one.
    preference: HelpPreferenceOut | None = None
    # Why the note did not become a rule: "truth" = it would change whether mistakes or
    # risks are mentioned (never allowed), "too_long".
    rule_rejected: str | None = None
    # Rules proposed because this reason repeated.
    proposed: list[HelpPreferenceOut] = Field(default_factory=list)


class HelpPreferenceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=2000)
    scope: str = Field(default="all", max_length=32)


class HelpPreferenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, min_length=1, max_length=2000)
    scope: str | None = Field(default=None, max_length=32)
    status: Literal["active", "off"] | None = None


class HelpPreferencesOut(BaseModel):
    items: list[HelpPreferenceOut]
    # When the owner locked the help_style profile block, the rules do not reach prompts.
    profile_locked: bool
    scopes: list[str] = Field(description="Scopes a rule may have")
    max_chars: int
