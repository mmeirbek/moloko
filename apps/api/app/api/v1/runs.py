from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentAuth, DbSession
from app.schemas.agents import AgentOut
from app.schemas.tasks import RunOut, RunTree, TaskOut
from app.services.tasks import run_tree

router = APIRouter(prefix="/runs", tags=["runs"])


@router.get("/{run_id}", response_model=RunTree, summary="A run, its task and its parts")
async def get_run_tree(run_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> RunTree:
    run, task, agents, parts = await run_tree(db, ctx.user.id, run_id)
    return RunTree(
        run=RunOut.model_validate(run),
        task=TaskOut.model_validate(task),
        team=[AgentOut.model_validate(a).model_dump(mode="json") for a in agents],
        subtasks=[TaskOut.model_validate(t) for t in parts],
    )
