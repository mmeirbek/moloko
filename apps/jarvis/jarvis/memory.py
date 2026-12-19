"""What Jarvis knows: the owner's context from moloko (the source of truth for memory, via the
IDE API and a personal access token), today's diary and the alarms (small local files: Jarvis is
a host app, and these are its own working notes, not the owner's memory)."""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx

from jarvis.config import Config

log = logging.getLogger("jarvis.memory")
CONTEXT_TTL = 600


class Diary:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.lock = threading.Lock()

    def _file(self, day: str) -> Path:
        return self.folder / f"{day}.jsonl"

    def add(self, who: str, text: str, now: datetime | None = None) -> None:
        now = now or datetime.now()
        self.folder.mkdir(parents=True, exist_ok=True)
        line = json.dumps(
            {"t": now.isoformat(timespec="seconds"), "who": who, "text": text}, ensure_ascii=False
        )
        with self.lock, self._file(now.date().isoformat()).open("a") as f:
            f.write(line + "\n")

    def day(self, day: str) -> list[dict[str, str]]:
        try:
            lines = self._file(day).read_text().splitlines()
        except OSError:
            return []
        out = []
        for line in lines:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return out

    def days(self) -> list[str]:
        return sorted((p.stem for p in self.folder.glob("*.jsonl")), reverse=True)

    def jarvis_said(self, limit: int = 20) -> list[str]:
        today = datetime.now().date().isoformat()
        return [e["text"] for e in self.day(today) if e.get("who") == "jarvis"][-limit:]


@dataclass
class Alarm:
    at: str
    label: str = ""


class Alarms:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.Lock()

    def _load(self) -> list[Alarm]:
        try:
            return [Alarm(**a) for a in json.loads(self.path.read_text())]
        except (OSError, ValueError, TypeError):
            return []

    def _save(self, alarms: list[Alarm]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([a.__dict__ for a in alarms], ensure_ascii=False))

    def add(self, at: str, label: str = "") -> None:
        with self.lock:
            alarms = [a for a in self._load() if a.at != at]
            self._save(sorted([*alarms, Alarm(at, label)], key=lambda a: a.at))

    def upcoming(self) -> list[Alarm]:
        return self._load()

    def due(self, now: datetime) -> list[Alarm]:
        """Alarms whose time has come; they are removed (an alarm rings once)."""
        with self.lock:
            alarms = self._load()
            ring = [a for a in alarms if datetime.fromisoformat(a.at) <= now]
            if ring:
                self._save([a for a in alarms if a not in ring])
            return ring


class Moloko:
    """``GET /api/v1/ide/context`` and ``/tasks`` with the owner's token; cached for 10 min.
    moloko down or no token → Jarvis works without it and says less about the plan."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.http = httpx.Client(timeout=10)
        self._cache: tuple[float, dict[str, object]] | None = None

    def _get(self, path: str) -> object:
        r = self.http.get(
            f"{self.cfg.moloko_url}/api/v1/ide{path}",
            headers={"Authorization": f"Bearer {self.cfg.moloko_token}"},
        )
        r.raise_for_status()
        return r.json()

    def snapshot(self) -> dict[str, object]:
        if not self.cfg.moloko_token:
            return {}
        if self._cache and time.monotonic() - self._cache[0] < CONTEXT_TTL:
            return self._cache[1]
        try:
            data = {"context": self._get("/context"), "tasks": self._get("/tasks")}
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("moloko unavailable: %s", exc)
            return self._cache[1] if self._cache else {}
        self._cache = (time.monotonic(), data)
        return data


_BLOCK = re.compile(r'<block name="[^"]*" label="([^"]*)">\s*(.*?)\s*</block>', re.S)
DONE = {"completed", "failed", "cancelled", "canceled", "archived"}


def profile_text(profile: str) -> str:
    """The profile's blocks without moloko's English preamble (it only costs the small model)."""
    blocks = _BLOCK.findall(profile)
    if not blocks:
        return profile.strip()
    return "\n".join(f"{label}: {body}" for label, body in blocks)


def about_text(snapshot: dict[str, object]) -> str:
    """Who the owner is (profile and facts): changes rarely, so it heads the prompt and the local
    model reuses its cache instead of reading ~900 tokens again for every command."""
    parts: list[str] = []
    ctx = snapshot.get("context")
    if isinstance(ctx, dict):
        if ctx.get("profile"):
            parts.append(f"Профиль владельца:\n{profile_text(str(ctx['profile']))[:1500]}")
        facts = [str(f) for f in ctx.get("facts", [])][:25]
        if facts:
            parts.append("Факты:\n" + "\n".join(f"- {f[:200]}" for f in facts))
    return "\n\n".join(parts) or "Данных о владельце пока нет."


def live_text(
    snapshot: dict[str, object], alarms: list[Alarm], diary: list[dict[str, str]], window: str = ""
) -> str:
    """What is going on now: tasks in work, alarms, today's last words, the screen. Short."""
    parts: list[str] = []
    tasks = snapshot.get("tasks")
    active = (
        [t for t in tasks if isinstance(t, dict) and t.get("status") not in DONE]
        if isinstance(tasks, list)
        else []
    )
    if active:
        lines = [f"- {t.get('title', '')} ({t.get('status', '')})" for t in active[:8]]
        parts.append("Задачи агентов moloko в работе:\n" + "\n".join(lines))
    parts.append("Будильники: " + (", ".join(f"{a.at} {a.label}".strip() for a in alarms) or "нет"))
    if diary:
        parts.append(
            "Сегодня в дневнике:\n"
            + "\n".join(
                f"- {e.get('t', '')[11:16]} {e.get('who')}: {e.get('text', '')[:160]}"
                for e in diary[-6:]
            )
        )
    if window:
        parts.append(f"Сейчас на экране: {window[:160]}")
    return "\n".join(parts)


def context_text(
    snapshot: dict[str, object], alarms: list[Alarm], diary: list[dict[str, str]], window: str = ""
) -> str:
    """Everything the model may know, as one DATA block."""
    return f"{about_text(snapshot)}\n\n{live_text(snapshot, alarms, diary, window)}"


def today_summary(alarms: list[Alarm], snapshot: dict[str, object], now: datetime) -> str:
    """What is on today, from what is really there: today's alarms and tasks in work."""
    today = now.date().isoformat()
    todays = [a for a in alarms if a.at.startswith(today)]
    tasks = snapshot.get("tasks")
    active = (
        [t for t in tasks if isinstance(t, dict) and t.get("status") not in DONE]
        if isinstance(tasks, list)
        else []
    )
    parts: list[str] = []
    if todays:
        parts.append(
            "Сегодня: "
            + ", ".join(f"в {a.at[11:16]}" + (f" {a.label}" if a.label else "") for a in todays)
            + "."
        )
    if active:
        parts.append(f"Агенты работают над задачами: {len(active)}.")
    if not parts:
        return (
            "На сегодня ничего не запланировано: ни будильников, ни задач. Поставить напоминание?"
        )
    return " ".join(parts)
