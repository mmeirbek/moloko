from __future__ import annotations

import uuid

from fastapi import APIRouter, Header

from app.api.deps import CurrentAuth, DbSession, QueueDep, SettingsDep
from app.schemas.agents import AgentModelUpdate, AgentOut, AgentRunRequest, StartedRun
from app.schemas.tasks import RunOut, TaskOut
from app.services.agents import AgentService
from app.services.idempotency import idempotent

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get(
    "",
    response_model=list[AgentOut],
    summary="The owner's two agents: Claude Code and Codex (made on first use)",
)
async def list_agents(ctx: CurrentAuth, db: DbSession, queue: QueueDep) -> list[AgentOut]:
    return [
        AgentOut.model_validate(a) for a in await AgentService(db, queue).list_agents(ctx.user.id)
    ]


@router.get("/{agent_id}", response_model=AgentOut)
async def get_agent(
    agent_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> AgentOut:
    return AgentOut.model_validate(await AgentService(db, queue).get(ctx.user.id, agent_id))


@router.patch("/{agent_id}", response_model=AgentOut, summary="Choose the agent's model")
async def set_agent_model(
    agent_id: uuid.UUID,
    body: AgentModelUpdate,
    ctx: CurrentAuth,
    db: DbSession,
    queue: QueueDep,
    settings: SettingsDep,
) -> AgentOut:
    agent = await AgentService(db, queue, settings).set_model(ctx.user.id, agent_id, body)
    return AgentOut.model_validate(agent)


@router.delete(
    "/{agent_id}/standing-approvals/{rule_id}",
    response_model=AgentOut,
    summary="Take back a «больше не спрашивать»: this kind of action needs approval again",
)
async def remove_standing_approval(
    agent_id: uuid.UUID, rule_id: str, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> AgentOut:
    agent = await AgentService(db, queue).remove_standing_approval(ctx.user.id, agent_id, rule_id)
    return AgentOut.model_validate(agent)


@router.post(
    "/{agent_id}/run", response_model=StartedRun, summary="Give the agent a task and start it"
)
async def run_agent(
    agent_id: uuid.UUID,
    body: AgentRunRequest,
    ctx: CurrentAuth,
    db: DbSession,
    queue: QueueDep,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> StartedRun:
    async def action() -> StartedRun:
        task, run = await AgentService(db, queue).run(ctx.user.id, agent_id, body)
        return StartedRun(
            task=TaskOut.model_validate(task),
            run=RunOut.model_validate(run) if run is not None else None,
        )

    return await idempotent(
        db,
        user_id=ctx.user.id,
        scope=f"POST /agents/{agent_id}/run",
        key=idempotency_key,
        body=body.model_dump(mode="json"),
        model=StartedRun,
        action=action,
    )


@router.post("/{agent_id}/pause", response_model=AgentOut)
async def pause_agent(
    agent_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> AgentOut:
    return AgentOut.model_validate(await AgentService(db, queue).pause(ctx.user.id, agent_id))


@router.post("/{agent_id}/resume", response_model=AgentOut)
async def resume_agent(
    agent_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> AgentOut:
    return AgentOut.model_validate(await AgentService(db, queue).resume(ctx.user.id, agent_id))


@router.post("/{agent_id}/stop", response_model=AgentOut)
async def stop_agent(
    agent_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, queue: QueueDep
) -> AgentOut:
    return AgentOut.model_validate(await AgentService(db, queue).stop(ctx.user.id, agent_id))
