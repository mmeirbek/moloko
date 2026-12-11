from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.outreach.settings import OutreachSettings


class TelegramStatus(BaseModel):
    connected: bool = Field(description="A bot token is saved")
    bot: str | None = Field(description="The bot's @username")
    linked: bool = Field(description="The owner's chat is linked (sent /start <code>)")
    link_code: str | None = Field(description="Send '/start <code>' to the bot to link the chat")
    token_hint: str | None = None
    conflict: bool = Field(
        False,
        description="Another program reads this bot's messages (Telegram answers 409 to moloko)",
    )


class OutreachOut(BaseModel):
    available: bool = Field(description="False when the server switched it off")
    settings: OutreachSettings
    sent_today: int
    last_check_at: datetime | None
    conversation_id: uuid.UUID | None = Field(description="The chat moloko writes into")
    telegram: TelegramStatus


class TelegramConnect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=20, max_length=200, description="From @BotFather")


class OutreachRunOut(BaseModel):
    sent: bool
    message: str | None
