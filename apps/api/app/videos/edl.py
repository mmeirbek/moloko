"""The edit decision list: the one contract between the pipeline and the render service
(``apps/render/render_server/edl.py`` validates the same shape). Paths are relative to the
media volume.

    {"size": [1080, 1920], "fps": 30, "duration": 64.2,
     "scenes": [{"start": 0.0, "end": 3.2,
                 "visual": {"kind": "video", "path": "…", "in": 0.0,
                            "motion": "zoom_in" | "zoom_out" | "none"},
                 "overlay": "3 ошибки новичка"}],
     "voice": {"path": "…"} | null,
     "captions": [{"w": "Три", "s": 0.1, "e": 0.32}]}
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.schemas.videos import Scene
from app.videos.timing import Timeline

SIZE = (1080, 1920)
FPS = 30
MIN_SCENE = 0.4  # shorter scenes (a word or two) join the next one
# Calm two-colour backgrounds for scenes without a picture (top → bottom).
PALETTE = (
    ("#1f2a44", "#3b5b92"),
    ("#2d1b3d", "#7a3e6b"),
    ("#13322e", "#2f7a5f"),
    ("#3a2412", "#a0612a"),
    ("#1b1b1b", "#4a4a4a"),
)


@dataclass(frozen=True)
class Visual:
    kind: str  # video | image
    path: str


def build(
    scenes: list[Scene],
    timeline: Timeline,
    visuals: list[Visual | None],
    voice_path: str | None,
    hook: str,
) -> dict[str, Any]:
    out_scenes: list[dict[str, Any]] = []
    carry: str = ""
    for i, (scene, (start, end)) in enumerate(zip(scenes, timeline.bounds, strict=True)):
        overlay = scene.on_screen.strip() or (hook.strip() if i == 0 else "")
        if end - start < MIN_SCENE and i < len(scenes) - 1:
            carry = carry or overlay
            continue
        visual = visuals[i]
        if visual is None:
            top, bottom = PALETTE[i % len(PALETTE)]
            look: dict[str, Any] = {"kind": "color", "colors": [top, bottom], "motion": "none"}
        else:
            look = {
                "kind": visual.kind,
                "path": visual.path,
                "in": 0.0,
                # Every picture moves: a slow zoom is a visual change inside a long scene.
                # Neighbours alternate, so two cuts in a row never look like one long zoom.
                "motion": "zoom_in" if len(out_scenes) % 2 == 0 else "zoom_out",
            }
        begin = out_scenes[-1]["end"] if out_scenes else 0.0
        out_scenes.append(
            {
                "start": round(begin, 3),
                "end": round(max(end, begin + MIN_SCENE), 3),
                "visual": look,
                "overlay": carry or overlay,
            }
        )
        carry = ""
    duration = round(max(timeline.duration, out_scenes[-1]["end"] if out_scenes else 0.0), 3)
    if out_scenes:
        out_scenes[-1]["end"] = duration
    return {
        "size": list(SIZE),
        "fps": FPS,
        "duration": duration,
        "scenes": out_scenes,
        "voice": {"path": voice_path} if voice_path else None,
        "captions": [{"w": w.w, "s": w.s, "e": w.e} for w in timeline.words],
    }
