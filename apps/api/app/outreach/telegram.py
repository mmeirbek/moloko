"""Telegram, the owner's own bot (Sprint 14; official Bot API, the owner's bot token).

Only one chat is ever served: the one the owner linked by sending ``/start <code>`` to the bot
(the code is shown in Settings). Messages from any other chat are ignored. The token is
encrypted at rest (``integrations``, kind ``telegram``) and never logged.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Literal

import httpx2

logger = logging.getLogger("moloko.telegram")

API = "https://api.telegram.org"
MAX_TEXT = 4000  # Telegram's limit is 4096


class TelegramError(Exception):
    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code  # Telegram's error_code (409: another program reads this bot)


@dataclass(frozen=True)
class Update:
    update_id: int
    chat_id: int
    text: str  # the text, or a photo's caption
    kind: Literal["text", "photo", "voice", "other"] = "text"
    file_id: str | None = None  # the voice message
    file_size: int | None = None


async def _call(token: str, method: str, payload: dict[str, Any], seconds: float) -> Any:
    try:
        async with httpx2.AsyncClient(timeout=seconds) as client:
            resp = await client.post(f"{API}/bot{token}/{method}", json=payload)
        data = resp.json()
    except (httpx2.HTTPError, ValueError) as exc:
        raise TelegramError(type(exc).__name__) from None
    if not isinstance(data, dict) or not data.get("ok"):
        description = data.get("description") if isinstance(data, dict) else None
        code = data.get("error_code") if isinstance(data, dict) else None
        raise TelegramError(
            str(description or f"HTTP {resp.status_code}")[:200],
            code if isinstance(code, int) else resp.status_code,
        )
    return data.get("result")


async def get_me(token: str) -> str:
    """The bot's @username (checks the token)."""
    result = await _call(token, "getMe", {}, 15)
    return str((result or {}).get("username") or "")


async def send_message(token: str, chat_id: int, text: str) -> None:
    for start in range(0, max(len(text), 1), MAX_TEXT):
        await _call(
            token, "sendMessage", {"chat_id": chat_id, "text": text[start : start + MAX_TEXT]}, 20
        )


async def get_updates(token: str, offset: int) -> list[Update]:
    result = await _call(
        token, "getUpdates", {"offset": offset, "timeout": 0, "allowed_updates": ["message"]}, 20
    )
    out: list[Update] = []
    for item in result or []:
        message = item.get("message") or {}
        chat = message.get("chat") or {}
        if not isinstance(item.get("update_id"), int) or not isinstance(chat.get("id"), int):
            continue
        text = message.get("text")
        caption = message.get("caption")
        voice = message.get("voice") or message.get("audio") or {}
        if isinstance(text, str):
            out.append(Update(item["update_id"], chat["id"], text))
        elif message.get("photo"):
            out.append(
                Update(
                    item["update_id"],
                    chat["id"],
                    caption if isinstance(caption, str) else "",
                    "photo",
                )
            )
        elif isinstance(voice.get("file_id"), str):
            size = voice.get("file_size")
            out.append(
                Update(
                    item["update_id"],
                    chat["id"],
                    "",
                    "voice",
                    voice["file_id"],
                    size if isinstance(size, int) else None,
                )
            )
        else:
            out.append(Update(item["update_id"], chat["id"], "", "other"))
    return out


async def download(token: str, file_id: str, max_bytes: int) -> bytes:
    """A file the owner sent (a voice message). Bot API serves files up to 20 MB."""
    result = await _call(token, "getFile", {"file_id": file_id}, 20)
    path = (result or {}).get("file_path")
    size = (result or {}).get("file_size")
    if not isinstance(path, str) or (isinstance(size, int) and size > max_bytes):
        raise TelegramError("file unavailable or too large")
    try:
        async with httpx2.AsyncClient(timeout=60) as client:
            resp = await client.get(f"{API}/file/bot{token}/{path}")
    except httpx2.HTTPError as exc:
        raise TelegramError(type(exc).__name__) from None
    if resp.status_code != 200 or len(resp.content) > max_bytes:
        raise TelegramError(f"HTTP {resp.status_code}")
    return resp.content
