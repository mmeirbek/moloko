"""The owner's switches for moloko writing first (Sprint 14), and its bookkeeping.

Stored in ``system_settings``: ``outreach`` (what the owner chose) and ``outreach_state``
(when it last checked, how many it sent today, the digest date, the Telegram cursor, the chat
the messages go to). On by default (owner's decision, 2026-12-03): moloko should write first
without being asked. Each check is a cheap model call; silence stays the default answer.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.system import SystemSetting

SETTINGS_KEY = "outreach"
STATE_KEY = "outreach_state"
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class OutreachSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    timezone: str = "UTC"
    timezone_chosen: bool = Field(
        False,
        description="The owner set the time zone; the app never replaces it with the device's",
    )
    interval_minutes: int = Field(60, ge=15, le=24 * 60)
    quiet_start: str = "22:00"
    quiet_end: str = "08:00"
    daily_cap: int = Field(3, ge=0, le=20)
    digest_enabled: bool = True
    digest_time: str = "08:30"
    telegram: bool = Field(
        False, description="Also send to Telegram (switched on when the chat is linked)"
    )
    pause_until: date | None = Field(None, description="'Don't write today': silent until then")

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("unknown time zone") from None
        return v

    @field_validator("quiet_start", "quiet_end", "digest_time")
    @classmethod
    def _hhmm(cls, v: str) -> str:
        if not _HHMM.match(v):
            raise ValueError("use HH:MM")
        return v


class OutreachState(BaseModel):
    last_check_at: datetime | None = None
    sent_date: date | None = None
    sent_count: int = 0
    digest_date: date | None = None
    conversation_id: uuid.UUID | None = None
    telegram_offset: int = 0
    telegram_link_code: str | None = None
    # When the digest last listed the help rules learned that week.
    help_week_at: datetime | None = None
    # Telegram answered getUpdates with 409: another program polls the same bot token.
    telegram_conflicts: int = 0
    telegram_conflict_at: datetime | None = None


async def _row(db: AsyncSession, user_id: uuid.UUID, key: str, lock: bool) -> SystemSetting | None:
    q = select(SystemSetting).where(SystemSetting.user_id == user_id, SystemSetting.key == key)
    if lock:
        q = q.with_for_update()
    return (await db.execute(q)).scalar_one_or_none()


async def _put(db: AsyncSession, user_id: uuid.UUID, key: str, value: dict[str, Any]) -> None:
    row = await _row(db, user_id, key, True)
    if row is None:
        db.add(SystemSetting(user_id=user_id, key=key, value=value))
    else:
        row.value = value
    await db.flush()


async def get_settings(db: AsyncSession, user_id: uuid.UUID) -> OutreachSettings:
    row = await _row(db, user_id, SETTINGS_KEY, False)
    try:
        return OutreachSettings.model_validate(row.value if row else {})
    except ValueError:
        return OutreachSettings()


async def save_settings(db: AsyncSession, user_id: uuid.UUID, value: OutreachSettings) -> None:
    await _put(db, user_id, SETTINGS_KEY, value.model_dump(mode="json"))


async def get_state(db: AsyncSession, user_id: uuid.UUID, *, lock: bool = False) -> OutreachState:
    row = await _row(db, user_id, STATE_KEY, lock)
    try:
        return OutreachState.model_validate(row.value if row else {})
    except ValueError:
        return OutreachState()


async def save_state(db: AsyncSession, user_id: uuid.UUID, state: OutreachState) -> None:
    await _put(db, user_id, STATE_KEY, state.model_dump(mode="json"))


def _hm(value: str) -> time:
    h, m = value.split(":")
    return time(int(h), int(m))


def local_now(s: OutreachSettings, now: datetime) -> datetime:
    return now.astimezone(ZoneInfo(s.timezone))


def in_quiet_hours(s: OutreachSettings, now: datetime) -> bool:
    t = local_now(s, now).time()
    start, end = _hm(s.quiet_start), _hm(s.quiet_end)
    if start == end:
        return False
    return start <= t < end if start < end else (t >= start or t < end)


def sent_today(s: OutreachSettings, state: OutreachState, now: datetime) -> int:
    return state.sent_count if state.sent_date == local_now(s, now).date() else 0


def paused(s: OutreachSettings, now: datetime) -> bool:
    """The owner's "don't write today": silent until the end of ``pause_until`` (local)."""
    return s.pause_until is not None and local_now(s, now).date() <= s.pause_until


def digest_due(s: OutreachSettings, state: OutreachState, now: datetime) -> bool:
    local = local_now(s, now)
    return (
        s.enabled
        and s.digest_enabled
        and not in_quiet_hours(s, now)
        and not paused(s, now)
        and state.digest_date != local.date()
        and local.time() >= _hm(s.digest_time)
        # a digest more than 3 hours late (the server was off) is skipped for the day
        and (local.hour * 60 + local.minute)
        - (_hm(s.digest_time).hour * 60 + _hm(s.digest_time).minute)
        <= 180
    )


def check_due(s: OutreachSettings, state: OutreachState, now: datetime) -> bool:
    if not s.enabled or s.daily_cap == 0 or in_quiet_hours(s, now) or paused(s, now):
        return False
    if sent_today(s, state, now) >= s.daily_cap:
        return False
    if state.last_check_at is None:
        return True
    return (now - state.last_check_at).total_seconds() >= s.interval_minutes * 60


# Telegram keeps one getUpdates reader per bot: a second one gets 409 "Conflict: terminated by
# other getUpdates request", and each update goes to whichever reader asked first.
CONFLICT_REPEATS = 3
CONFLICT_WINDOW = timedelta(minutes=15)


def note_telegram_conflict(state: OutreachState, now: datetime) -> bool:
    """Count one 409. True exactly when the conflicts just became "repeated" (log it once)."""
    at = state.telegram_conflict_at
    if at is None or now - at > CONFLICT_WINDOW:
        state.telegram_conflicts = 0
    state.telegram_conflicts += 1
    state.telegram_conflict_at = now
    return state.telegram_conflicts == CONFLICT_REPEATS


def telegram_conflict(state: OutreachState, now: datetime) -> bool:
    """Another program reads this bot (409 again and again within the last 15 minutes)."""
    at = state.telegram_conflict_at
    recent = at is not None and now - at <= CONFLICT_WINDOW
    return recent and state.telegram_conflicts >= CONFLICT_REPEATS
