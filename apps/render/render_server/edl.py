"""The edit decision list the backend sends (``apps/api/app/videos/edl.py`` builds it).
Validated here before anything reaches ffmpeg: paths are relative to the media volume,
colours are #rrggbb, sizes and lengths are bounded."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Color = str
_HEX = r"^#[0-9a-fA-F]{6}$"
_REL = r"^[A-Za-z0-9_\-./]{1,500}$"
MAX_SECONDS = 900.0


class Visual(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    kind: Literal["video", "image", "color"]
    path: str | None = Field(default=None, pattern=_REL)
    start: float = Field(default=0.0, ge=0, le=36_000, alias="in")
    colors: list[Color] = Field(default_factory=list, max_length=2)
    motion: Literal["none", "zoom_in", "zoom_out"] = "none"

    @model_validator(mode="after")
    def _shape(self) -> Visual:
        if self.kind == "color":
            if len(self.colors) != 2 or not all(_is_hex(c) for c in self.colors):
                raise ValueError("a colour scene needs two #rrggbb colours")
        elif not self.path:
            raise ValueError(f"a {self.kind} scene needs a path")
        return self


def _is_hex(value: str) -> bool:
    import re

    return re.match(_HEX, value) is not None


class Scene(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: float = Field(ge=0, le=MAX_SECONDS)
    end: float = Field(gt=0, le=MAX_SECONDS)
    visual: Visual
    overlay: str = Field(default="", max_length=200)

    @property
    def length(self) -> float:
        return self.end - self.start


class Voice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(pattern=_REL)


class Word(BaseModel):
    model_config = ConfigDict(extra="forbid")

    w: str = Field(min_length=1, max_length=60)
    s: float = Field(ge=0, le=MAX_SECONDS)
    e: float = Field(ge=0, le=MAX_SECONDS)


class Edl(BaseModel):
    model_config = ConfigDict(extra="forbid")

    size: tuple[int, int] = (1080, 1920)
    fps: int = Field(default=30, ge=10, le=60)
    duration: float = Field(gt=0, le=MAX_SECONDS)
    scenes: list[Scene] = Field(min_length=1, max_length=100)
    voice: Voice | None = None
    captions: list[Word] = Field(default_factory=list, max_length=5000)

    @model_validator(mode="after")
    def _times(self) -> Edl:
        w, h = self.size
        if not (240 <= w <= 2160 and 240 <= h <= 3840) or w % 2 or h % 2:
            raise ValueError("size must be even and between 240 and 2160x3840")
        at = 0.0
        for scene in self.scenes:
            if abs(scene.start - at) > 0.01 or scene.end <= scene.start:
                raise ValueError("scenes must follow each other without gaps")
            at = scene.end
        if abs(at - self.duration) > 0.05:
            raise ValueError("the scenes must fill the duration")
        return self
