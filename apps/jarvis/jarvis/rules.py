"""When Jarvis speaks first. Pure: an observation of the desktop in, events out.

Owner's rules (2026-12-19): greet in the morning with the day's plan; late at night in YouTube
for long → tell him to go to sleep, again while he stays; a long stretch without a break →
suggest one. No daily cap; the wording comes from the model, never the same sentence twice."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from jarvis.config import Config

ENTERTAINMENT = (
    "youtube",
    "twitch",
    "netflix",
    "tiktok",
    "кинопоиск",
    "kinopoisk",
    "rutube",
    "vk видео",
    "vk video",
    "reels",
    "shorts",
    "аниме",
    "anime",
)
NIGHT_START = (0, 30)  # after 00:30 …
NIGHT_END = 5  # … and before 05:00
NIGHT_AFTER = timedelta(minutes=20)
NIGHT_REPEAT = timedelta(minutes=30)
BREAK_AFTER = timedelta(hours=2)
BREAK_GAP = timedelta(minutes=5)  # no activity this long = a break
MORNING_UNTIL = 12


@dataclass
class Observation:
    now: datetime
    window: str  # class + title of the focused window, lower case not required
    active: bool  # the owner did something since the last look


@dataclass
class State:
    greeted: str = ""  # ISO date of the last morning greeting
    last_active: str = ""
    session_start: str = ""
    fun_since: str = ""
    last_sleep_nudge: str = ""
    last_break_nudge: str = ""

    @classmethod
    def load(cls, path: Path) -> State:
        try:
            return cls(**json.loads(path.read_text()))
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self)))
        tmp.replace(path)


def _t(value: str) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def is_entertainment(window: str) -> bool:
    w = window.lower()
    return any(word in w for word in ENTERTAINMENT)


def is_night(now: datetime) -> bool:
    return (now.hour, now.minute) >= NIGHT_START and now.hour < NIGHT_END


def volume_for(now: datetime, cfg: Config) -> float:
    """70 % by day, 45 % at night (owner: «ночью чуть-чуть снизить громкость»)."""
    night = now.hour >= cfg.night_from or now.hour < cfg.night_to
    return cfg.night_volume if night else cfg.day_volume


def evaluate(state: State, obs: Observation, cfg: Config) -> list[str]:
    """Update ``state`` with ``obs``; return the events due now: morning, sleep, break."""
    now, events = obs.now, []
    last_active = _t(state.last_active)
    if obs.active:
        if last_active is None or now - last_active > BREAK_GAP:
            state.session_start = now.isoformat()
        state.last_active = now.isoformat()

    if (
        obs.active
        and cfg.morning_from <= now.hour < MORNING_UNTIL
        and state.greeted != now.date().isoformat()
    ):
        state.greeted = now.date().isoformat()
        events.append("morning")

    fun = is_entertainment(obs.window)
    if fun and not state.fun_since:
        state.fun_since = now.isoformat()
    elif not fun:
        state.fun_since = ""
    fun_since = _t(state.fun_since)
    last_sleep = _t(state.last_sleep_nudge)
    if (
        fun_since is not None
        and is_night(now)
        and now - fun_since >= NIGHT_AFTER
        and (last_sleep is None or now - last_sleep >= NIGHT_REPEAT)
    ):
        state.last_sleep_nudge = now.isoformat()
        events.append("sleep")

    start, last_break = _t(state.session_start), _t(state.last_break_nudge)
    if (
        obs.active
        and start is not None
        and now - start >= BREAK_AFTER
        and (last_break is None or last_break < start or now - last_break >= BREAK_AFTER)
        and "sleep" not in events
    ):
        state.last_break_nudge = now.isoformat()
        events.append("break")
    return events
