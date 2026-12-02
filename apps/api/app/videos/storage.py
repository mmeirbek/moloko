"""Where media lives: the `media` volume at MEDIA_ROOT, shared with the render service.

    projects/<project_id>/{uploads,stock,voice,renders}/<asset_id>.<ext>

Paths in the database are relative to MEDIA_ROOT; the render service resolves them against
its own mount of the same volume, so no absolute host path ever crosses a service boundary.
"""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path, PurePosixPath

from app.core.config import Settings

FOLDERS = {
    "voice": "voice",
    "clip": "uploads",
    "image": "uploads",
    "stock": "stock",
    "render": "renders",
    "poster": "renders",
}

# Upload type → file extension we store it under (the render service probes the bytes).
EXTENSIONS = {
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/aac": "aac",
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "video/mp4": "mp4",
    "video/quicktime": "mov",
    "video/webm": "webm",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


class MediaStore:
    def __init__(self, settings: Settings, root: Path | None = None) -> None:
        self.root = root if root is not None else Path(settings.media_root)

    def project_dir(self, project_id: uuid.UUID) -> Path:
        return self.root / "projects" / str(project_id)

    def new_relative(
        self, project_id: uuid.UUID, folder: str, asset_id: uuid.UUID, ext: str
    ) -> str:
        return str(PurePosixPath("projects", str(project_id), folder, f"{asset_id}.{ext}"))

    def resolve(self, relative: str) -> Path:
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError("path outside the media store")
        return path

    def remove_project(self, project_id: uuid.UUID) -> None:
        shutil.rmtree(self.project_dir(project_id), ignore_errors=True)


def extension_for(content_type: str, filename: str) -> str:
    known = EXTENSIONS.get(content_type.split(";")[0].strip().lower())
    if known:
        return known
    suffix = PurePosixPath(filename).suffix.lower().lstrip(".")
    return suffix if suffix.isalnum() and 1 <= len(suffix) <= 5 else "bin"
