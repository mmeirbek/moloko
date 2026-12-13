"""Render and project status changes. Each writes its event in the caller's transaction
(invariant 4); the caller commits with ``app.events.bus.commit``."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.events import bus
from app.models.video import VideoProject, VideoRender

ACTIVE = ("queued", "running")
TERMINAL = ("completed", "failed", "cancelled")
ALLOWED = {
    "queued": {"running", "cancelled", "failed"},
    "running": {"queued", "completed", "failed", "cancelled"},
}


class BadRenderTransition(Exception):
    pass


async def set_render(
    db: AsyncSession,
    render: VideoRender,
    status: str | None = None,
    *,
    step: str | None = None,
    error: str | None = None,
    progress: int | None = None,
) -> None:
    """Move a render on (status and/or step) and log it. Terminal renders never move.
    ``progress`` (0-100) belongs to the current step: any move clears it."""
    if status is not None and status != render.status:
        if status not in ALLOWED.get(render.status, set()):
            raise BadRenderTransition(f"{render.status} → {status}")
        render.status = status
        now = datetime.now(UTC)
        if status == "running":
            render.started_at = now
        if status in TERMINAL:
            render.finished_at = now
        if status in ("completed", "cancelled"):
            render.step = ""  # a failed render keeps its step: the page shows where it failed
    if step is not None and render.status == "running":
        render.step = step
    if status is not None or step is not None:
        render.progress = None
    if progress is not None and render.status == "running":
        render.progress = progress
    if error is not None:
        render.error = error[:2000]
    await bus.emit(
        db,
        user_id=render.user_id,
        type="video.render_updated",
        payload={
            "render_id": str(render.id),
            "project_id": str(render.project_id),
            "status": render.status,
            "step": render.step,
            "progress": render.progress,
        },
    )


async def project_changed(db: AsyncSession, project: VideoProject) -> None:
    await bus.emit(
        db,
        user_id=project.user_id,
        type="video.project_updated",
        payload={"project_id": str(project.id), "status": project.status},
    )
