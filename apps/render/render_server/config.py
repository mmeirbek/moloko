from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    media_root: Path
    threads: int
    timeout_seconds: float
    fonts_dir: Path
    font: str

    @classmethod
    def from_env(cls) -> Config:
        return cls(
            media_root=Path(os.environ.get("MEDIA_ROOT", "/data/media")),
            threads=int(os.environ.get("RENDER_THREADS", "6")),
            timeout_seconds=float(os.environ.get("RENDER_TIMEOUT_SECONDS", "1200")),
            fonts_dir=Path(os.environ.get("RENDER_FONTS_DIR", "/usr/share/fonts")),
            font=os.environ.get("RENDER_FONT", "Montserrat"),
        )
