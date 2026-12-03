"""Checkpoints of a task's workspace (sprint 22): taken after turns, read and reverted by the
owner from the task page. The git work is in app/workspaces/checkpoints.py; this module keeps
the rows, the events and the audit trail.

A checkpoint that cannot be taken (no git, a timeout, a full disk) is logged and never fails
the task: the work matters more than its history.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.state import ACTIVE_TASK
from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.events import bus
from app.models.agent import AgentTurn
from app.models.checkpoint import WorkspaceCheckpoint
from app.models.task import Task
from app.models.tooling import Workspace
from app.services.audit import AuditService
from app.services.workspaces import WorkspaceService, workspace_dir
from app.tools.base import ScopeError
from app.workspaces import checkpoints as git
from app.workspaces.paths import normalise

logger = logging.getLogger("moloko.checkpoints")


def checkpoint_payload(row: WorkspaceCheckpoint) -> dict[str, Any]:
    from app.schemas.tasks import CheckpointOut

    return CheckpointOut.model_validate(row).model_dump(mode="json")


async def _record(
    db: AsyncSession,
    ws: Workspace,
    snap: git.Snapshot,
    *,
    kind: str,
    task_id: uuid.UUID | None,
    run_id: uuid.UUID | None = None,
    turn_id: uuid.UUID | None = None,
    agent_id: uuid.UUID | None = None,
) -> WorkspaceCheckpoint:
    row = WorkspaceCheckpoint(
        user_id=ws.user_id,
        workspace_id=ws.id,
        task_id=task_id,
        run_id=run_id,
        turn_id=turn_id,
        kind=kind,
        commit_sha=snap.commit,
        parent_sha=snap.parent,
        files_changed=len(snap.files),
        additions=snap.additions,
        deletions=snap.deletions,
    )
    db.add(row)
    await db.flush()
    await bus.emit(
        db,
        user_id=ws.user_id,
        type="workspace.checkpoint",
        agent_id=agent_id,
        task_id=task_id,
        run_id=run_id,
        payload={"checkpoint": checkpoint_payload(row)},
    )
    return row


async def take(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    user_id: uuid.UUID,
    task_id: uuid.UUID,
    run_id: uuid.UUID,
    agent_id: uuid.UUID | None,
    kind: str,
) -> WorkspaceCheckpoint | None:
    """Snapshot the task's workspace if its files changed since the last checkpoint. A ``turn``
    checkpoint belongs to the run's latest finished turn."""
    try:
        async with sessionmaker() as db:
            ws = await WorkspaceService(db, settings).for_task(user_id, task_id)
            if ws is None or ws.cleaned_at is not None:
                return None
            ws_id = ws.id
        snap = await git.capture(settings.workspace_root, ws_id, workspace_dir(settings, ws_id))
        if snap is None:
            return None
        async with sessionmaker() as db:
            ws = await db.get(Workspace, ws_id)
            assert ws is not None
            turn_id = None
            if kind == "turn":
                turn_id = (
                    await db.execute(
                        select(AgentTurn.id)
                        .where(AgentTurn.run_id == run_id, AgentTurn.status != "running")
                        .order_by(AgentTurn.ordinal.desc())
                        .limit(1)
                    )
                ).scalar()
            row = await _record(
                db,
                ws,
                snap,
                kind=kind,
                task_id=task_id,
                run_id=run_id,
                turn_id=turn_id,
                agent_id=agent_id,
            )
            await bus.commit(db)
            return row
    except (git.CheckpointError, OSError) as exc:
        logger.warning(
            "checkpoint_failed", extra={"task_id": str(task_id), "error": str(exc)[:200]}
        )
        return None


class CheckpointService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db, self.settings = db, settings

    async def _task(self, user_id: uuid.UUID, task_id: uuid.UUID) -> Task:
        task = await self.db.get(Task, task_id)
        if task is None or task.user_id != user_id:
            raise NotFound("Task not found.")
        return task

    async def for_task(self, user_id: uuid.UUID, task_id: uuid.UUID) -> list[WorkspaceCheckpoint]:
        await self._task(user_id, task_id)
        rows = await self.db.execute(
            select(WorkspaceCheckpoint)
            .where(WorkspaceCheckpoint.task_id == task_id)
            .order_by(WorkspaceCheckpoint.created_at)
        )
        return list(rows.scalars())

    async def get(
        self, user_id: uuid.UUID, task_id: uuid.UUID, checkpoint_id: uuid.UUID
    ) -> WorkspaceCheckpoint:
        await self._task(user_id, task_id)
        row = await self.db.get(WorkspaceCheckpoint, checkpoint_id)
        if row is None or row.user_id != user_id or row.task_id != task_id:
            raise NotFound("Checkpoint not found.")
        return row

    def _where(self, row: WorkspaceCheckpoint) -> tuple[str, uuid.UUID, Any]:
        return (
            self.settings.workspace_root,
            row.workspace_id,
            workspace_dir(self.settings, row.workspace_id),
        )

    async def files(
        self, user_id: uuid.UUID, task_id: uuid.UUID, checkpoint_id: uuid.UUID
    ) -> list[git.FileChange]:
        row = await self.get(user_id, task_id, checkpoint_id)
        root, ws_id, tree = self._where(row)
        try:
            return await git.changes(
                git.shadow_dir(root, ws_id), tree, row.parent_sha, row.commit_sha
            )
        except (git.CheckpointError, OSError):
            raise NotFound("This checkpoint is gone (the workspace was cleaned up).") from None

    async def patch(
        self, user_id: uuid.UUID, task_id: uuid.UUID, checkpoint_id: uuid.UUID, path: str
    ) -> tuple[str, bool]:
        row = await self.get(user_id, task_id, checkpoint_id)
        try:
            clean = str(normalise(path))
        except ScopeError as exc:
            raise AppError(str(exc), code="invalid_path", status_code=422) from None
        root, ws_id, tree = self._where(row)
        try:
            return await git.patch(root, ws_id, tree, row.parent_sha, row.commit_sha, clean)
        except (git.CheckpointError, OSError):
            raise NotFound("This checkpoint is gone (the workspace was cleaned up).") from None

    async def _busy(self, user_id: uuid.UUID, workspace_id: uuid.UUID) -> bool:
        """Whether a task that works in this workspace is still active."""
        active = (
            await self.db.execute(
                select(Task.id).where(
                    Task.user_id == user_id, Task.status.in_([s.value for s in ACTIVE_TASK])
                )
            )
        ).scalars()
        service = WorkspaceService(self.db, self.settings)
        for other in list(active):
            ws = await service.for_task(user_id, other)
            if ws is not None and ws.id == workspace_id:
                return True
        return False

    async def revert(
        self, user_id: uuid.UUID, task_id: uuid.UUID, checkpoint_id: uuid.UUID
    ) -> WorkspaceCheckpoint | None:
        """Put the workspace back to this checkpoint. The state before is kept as a checkpoint
        of its own, so the revert can be reverted too. Returns the new checkpoint (None when
        the workspace already was exactly like that)."""
        row = await self.get(user_id, task_id, checkpoint_id)
        ws = await self.db.get(Workspace, row.workspace_id)
        if ws is None or ws.cleaned_at is not None:
            raise NotFound("This checkpoint is gone (the workspace was cleaned up).")
        if await self._busy(user_id, ws.id):
            raise Conflict(
                "An agent is working in this folder. Stop or wait for it, then go back.",
                code="workspace_busy",
            )
        root, ws_id, tree = self._where(row)
        try:
            before, after = await git.restore(root, ws_id, tree, row.commit_sha)
        except git.CheckpointError as exc:
            raise Conflict(f"Could not go back: {exc}", code="revert_failed") from None
        if before is not None:
            await _record(self.db, ws, before, kind="before_revert", task_id=task_id)
        new = (
            await _record(self.db, ws, after, kind="revert", task_id=task_id)
            if after is not None
            else None
        )
        await AuditService(self.db).record(
            "workspace.reverted",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="workspace",
            resource_id=str(ws.id),
            details={"task_id": str(task_id), "checkpoint_id": str(row.id)},
        )
        await bus.emit(
            self.db,
            user_id=user_id,
            type="workspace.reverted",
            task_id=task_id,
            payload={"workspace_id": str(ws.id), "checkpoint_id": str(row.id)},
        )
        await bus.commit(self.db)
        return new
