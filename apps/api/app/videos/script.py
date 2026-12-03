"""The script: scenes as stored in ``video_projects.script`` and small facts about them."""

from __future__ import annotations

import hashlib
from typing import Any

from pydantic import ValidationError

from app.schemas.videos import Scene

# Calm Russian/English speech: about 150 words a minute.
WORDS_PER_SECOND = 2.5
# A scene with nothing to say still shows its text for this long.
SILENT_SCENE_SECONDS = 2.0


def scenes_of(raw: list[dict[str, Any]] | None) -> list[Scene]:
    out: list[Scene] = []
    for item in raw or []:
        try:
            out.append(Scene.model_validate(item))
        except ValidationError:
            continue  # written by an older version: skip rather than break the page
    return out


def dump(scenes: list[Scene]) -> list[dict[str, Any]]:
    return [s.model_dump(mode="json") for s in scenes]


def spoken_text(scenes: list[Scene]) -> str:
    return "\n".join(s.say.strip() for s in scenes if s.say.strip())


def text_hash(scenes: list[Scene]) -> str:
    return hashlib.sha256(spoken_text(scenes).encode()).hexdigest()[:16]


def estimate_seconds(scenes: list[Scene]) -> float:
    total = 0.0
    for s in scenes:
        words = len(s.say.split())
        total += words / WORDS_PER_SECOND if words else SILENT_SCENE_SECONDS
    return round(total, 1)
