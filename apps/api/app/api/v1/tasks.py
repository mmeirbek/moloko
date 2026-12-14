from __future__ import annotations

import uuid

from fastapi import APIRouter, Header, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import CurrentAuth, DbSession, QueueDep, SettingsDep
from app.api.v1.chats import UPLOAD_BODY
from app.models.event import AgentEvent
from app.schemas.common import Page
from app.schemas.tasks import (
    CheckpointFileOut,
    CheckpointOut,
    CheckpointPatchOut,
    EventOut,
    RunOut,
    TaskContinue,
    TaskCostOut,
    TaskCreate,
    TaskDetail,
    TaskFileOut,
    TaskFilter,
    TaskOut,
    TaskOwnerMessage,
    TaskUpdate,
    TurnOut,
)
from app.services.checkpoints import CheckpointService
from app.services.idempotency import idempotent
from app.services.task_files import receive_task_file
from app.services.tasks import TaskService

router = APIRouter(prefix="/tasks", tags=["tasks"])


def event_out(e: AgentEvent) -> EventOut:
    return EventOut(
        id=e.id,
        seq=e.seq,
        type=e.type,
        version=e.version,
        timestamp=e.created_at,
        agent_id=e.agent_id,
        task_id=e.task_id,
        run_id=e.run_id,
        payload=e.payload,
    )


@router.get("", response_model=Page[TaskOut])
async def list_tasks(
    ctx: CurrentAuth,
    db: DbSession,
    queue: QueueDep,
    status_filter: TaskFilter = Query("all", alias="status"),  # noqa: B008
    q: str | None = Query(None, max_length=200),
    agent_id: uuid.UUID | None = None,
    parent_task_id: uuid.UUID | None = None,
    include_subtasks: bool = False,
    limit: int = Query(50, ge=1, le=200),
    cursor: str | None = None,
    starred: bool = Query(False, description="Only the favourites"),
    project_id: uuid.UUID | None = None,  # only this project's
) -> Page[TaskOut]:
    rows, next_cursor = await TaskService(db, queue).list_tasks(
        ctx.user.id,
        starred=starred,
        project_id=project_id,
        status=status_filter,
        q=q,
        agent_id=agent_id,
        parent_task_id=parent_task_id,
        include_subtasks=include_subtasks,
        limit=limit,
        cursor=cursor,
    )
    return Page(items=[TaskOut.model_validate(t) for t in rows], next_cursor=next_cursor)


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    body: TaskCreate,
    ctx: CurrentAuth,
    db: DbSession,
    queue: QueueDep,
    settings: SettingsDep,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> TaskOut:
    async def action() -> TaskOut:
        service = TaskService(db, queue, settings)
        return TaskOut.model_validate(await service.create(ctx.user.id, body))

    return await idempotent(
        db,
        user_id=ctx.user.id,
        scope="POST /tasks",
        key=idempotency_key,
        body=body.model_dump(mode="json"),
        model=TaskOut,
        action=action,
    )


@router.get("/{task_id}", response_model=TaskDetail)
async def get_task(
    task_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> TaskDetail:
    service = TaskService(db, queue)
    task = await service.get(ctx.user.id, task_id)
    run = await service.run_of(task)
    return TaskDetail(
        task=TaskOut.model_validate(task),
        subtasks=[TaskOut.model_validate(t) for t in await service.subtasks(task.id)],
        run=RunOut.model_validate(run) if run else None,
    )


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: uuid.UUID, body: TaskUpdate, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> TaskOut:
    return TaskOut.model_validate(await TaskService(db, queue).update(ctx.user.id, task_id, body))


@router.post("/{task_id}/cancel", response_model=TaskOut)
async def cancel_task(
    task_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> TaskOut:
    return TaskOut.model_validate(await TaskService(db, queue).cancel(ctx.user.id, task_id))


@router.post("/{task_id}/retry", response_model=TaskOut, summary="Retry as a new attempt")
async def retry_task(
    task_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    queue: QueueDep,
    settings: SettingsDep,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> TaskOut:
    async def action() -> TaskOut:
        service = TaskService(db, queue, settings)
        return TaskOut.model_validate(await service.retry(ctx.user.id, task_id))

    return await idempotent(
        db,
        user_id=ctx.user.id,
        scope=f"POST /tasks/{task_id}/retry",
        key=idempotency_key,
        body={},
        model=TaskOut,
        action=action,
    )


@router.post(
    "/{task_id}/continue",
    response_model=TaskOut,
    summary="Continue a finished task from where it stopped, or reply to its result",
)
async def continue_task(
    task_id: uuid.UUID,
    body: TaskContinue,
    ctx: CurrentAuth,
    db: DbSession,
    queue: QueueDep,
    settings: SettingsDep,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> TaskOut:
    async def action() -> TaskOut:
        return TaskOut.model_validate(
            await TaskService(db, queue, settings).continue_from_stop(
                ctx.user.id, task_id, (body.instruction or "").strip() or None, body.pictures
            )
        )

    return await idempotent(
        db,
        user_id=ctx.user.id,
        scope=f"POST /tasks/{task_id}/continue",
        key=idempotency_key,
        body=body.model_dump(mode="json"),
        model=TaskOut,
        action=action,
    )


@router.post(
    "/{task_id}/message",
    response_model=TaskOut,
    summary="Write to the agent while it works (read before its next step)",
)
async def message_task_agent(
    task_id: uuid.UUID,
    body: TaskOwnerMessage,
    ctx: CurrentAuth,
    db: DbSession,
    queue: QueueDep,
    settings: SettingsDep,
) -> TaskOut:
    return TaskOut.model_validate(
        await TaskService(db, queue, settings).message_agent(
            ctx.user.id, task_id, body.text.strip(), body.pictures
        )
    )


@router.post(
    "/{task_id}/files",
    response_model=TaskFileOut,
    status_code=status.HTTP_201_CREATED,
    summary="Send the task a file: saved in its workspace (inbox/) for its agents to read",
    openapi_extra=UPLOAD_BODY,
)
async def upload_task_file(
    task_id: uuid.UUID,
    request: Request,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> TaskFileOut:
    # Streamed to disk as it arrives (app/services/files.py), never into memory.
    return await receive_task_file(db, settings, ctx.user.id, task_id, request)


@router.get("/{task_id}/events", response_model=list[EventOut], summary="Execution history")
async def task_events(
    task_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    queue: QueueDep,
    limit: int = Query(500, ge=1, le=2000),
) -> list[EventOut]:
    return [
        event_out(e) for e in await TaskService(db, queue).events(ctx.user.id, task_id, limit=limit)
    ]


@router.get("/{task_id}/cost", response_model=TaskCostOut, summary="What the task's run cost")
async def task_cost(
    task_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> TaskCostOut:
    return TaskCostOut(cost_usd=await TaskService(db, queue).cost(ctx.user.id, task_id))


@router.get("/{task_id}/turns", response_model=list[TurnOut], summary="The run's turns")
async def task_turns(
    task_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> list[TurnOut]:
    turns = await TaskService(db, queue).turns(ctx.user.id, task_id)
    return [TurnOut.model_validate(t) for t in turns]


@router.get(
    "/{task_id}/checkpoints",
    response_model=list[CheckpointOut],
    summary="Git checkpoints of the task's workspace",
)
async def task_checkpoints(
    task_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> list[CheckpointOut]:
    rows = await CheckpointService(db, settings).for_task(ctx.user.id, task_id)
    return [CheckpointOut.model_validate(r) for r in rows]


@router.get(
    "/{task_id}/checkpoints/{checkpoint_id}/files",
    response_model=list[CheckpointFileOut],
    summary="Files a checkpoint changed, with line counts",
)
async def checkpoint_files(
    task_id: uuid.UUID,
    checkpoint_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> list[CheckpointFileOut]:
    files = await CheckpointService(db, settings).files(ctx.user.id, task_id, checkpoint_id)
    return [
        CheckpointFileOut(
            path=f.path, status=f.status, additions=f.additions, deletions=f.deletions
        )
        for f in files
    ]


@router.get(
    "/{task_id}/checkpoints/{checkpoint_id}/patch",
    response_model=CheckpointPatchOut,
    summary="One file's diff in a checkpoint",
)
async def checkpoint_patch(
    task_id: uuid.UUID,
    checkpoint_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    path: str = Query(..., min_length=1, max_length=512),
) -> CheckpointPatchOut:
    text, truncated = await CheckpointService(db, settings).patch(
        ctx.user.id, task_id, checkpoint_id, path
    )
    return CheckpointPatchOut(path=path, patch=text, truncated=truncated)


@router.post(
    "/{task_id}/checkpoints/{checkpoint_id}/revert",
    response_model=CheckpointOut | None,
    summary="Put the workspace back to this checkpoint (the state before is kept)",
)
async def revert_checkpoint(
    task_id: uuid.UUID,
    checkpoint_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> CheckpointOut | None:
    row = await CheckpointService(db, settings).revert(ctx.user.id, task_id, checkpoint_id)
    return CheckpointOut.model_validate(row) if row is not None else None


@router.get(
    "/{task_id}/export.md",
    response_class=Response,
    responses={200: {"content": {"text/markdown": {}}}},
    summary="The task and its result as a Markdown file",
)
async def export_markdown(
    task_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> Response:
    from urllib.parse import quote

    from app.services.export import safe_name, task_markdown

    task = await TaskService(db, queue).get(ctx.user.id, task_id)
    return Response(
        content=task_markdown(task).encode(),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{quote(safe_name(task.title))}.md"
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/{task_id}/export.pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
    summary="Print the task's result to PDF (sandbox browser, no network)",
)
async def export_pdf(
    task_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep, settings: SettingsDep
) -> Response:
    from urllib.parse import quote

    from app.services.export import task_pdf
    from app.workers import jobs

    task = await TaskService(db, queue).get(ctx.user.id, task_id)
    name, data = await task_pdf(db, settings, jobs.make_sandbox(settings), task)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


# --- Sprint 18: spec first — the owner approves a coding plan before any code ---------------


class PlanDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback: str = Field(default="", max_length=4000, description="What to change (reject)")


@router.post("/{task_id}/plan/approve", response_model=TaskOut, summary="Approve a coding plan")
async def approve_plan(
    task_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> TaskOut:
    return await _decide(task_id, ctx, db, queue, approve=True, feedback="")


@router.post("/{task_id}/plan/reject", response_model=TaskOut, summary="Send it back with notes")
async def reject_plan(
    task_id: uuid.UUID, body: PlanDecision, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> TaskOut:
    return await _decide(task_id, ctx, db, queue, approve=False, feedback=body.feedback)


async def _decide(
    task_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    queue: QueueDep,
    *,
    approve: bool,
    feedback: str,
) -> TaskOut:
    from app.agents import waiting
    from app.events import bus
    from app.orchestrator.plan_approval import decide

    await decide(db, ctx.user.id, task_id, approve=approve, feedback=feedback)
    await bus.commit(db)
    await waiting.after_change(db, queue, ctx.user.id)
    return TaskOut.model_validate(await TaskService(db, queue).get(ctx.user.id, task_id))
