"""The owner's two agents, Claude Code and Codex (owner's decision 2026-12-20: no own agents,
no Orchestrator): they exist for every owner, the owner picks their model, gives them tasks
and pauses / resumes / stops them."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.engine import (
    agent_payload,
    lock_agent,
    lock_task,
    release_agent,
    set_agent_status,
    set_task_status,
)
from app.agents.roster import cli_models, default_agent, ensure_cli_agents
from app.agents.state import (
    ACTIVE_AGENT,
    AgentStatus,
    AgentType,
    InvalidTransition,
    TaskStatus,
    agent_transition_allowed,
)
from app.core.config import Settings
from app.core.errors import NotFound
from app.events import bus
from app.models.agent import Agent, AgentRun
from app.models.task import Task
from app.providers.gateway import ModelUnavailable
from app.schemas.agents import AgentModelUpdate, AgentRunRequest
from app.schemas.tasks import TaskCreate
from app.services.audit import AuditService
from app.services.system import ensure_engine_running
from app.services.tasks import TaskService, after_cancel
from app.tasks.queue import TaskEnqueuer

logger = logging.getLogger("moloko.agents")


async def start_task(
    db: AsyncSession,
    queue: TaskEnqueuer | None,
    user_id: uuid.UUID,
    *,
    title: str,
    description: str,
    conversation_id: uuid.UUID | None = None,
    attachment_ids: list[uuid.UUID] | None = None,
    settings: Settings | None = None,
    agent_id: uuid.UUID | None = None,
) -> tuple[Task, AgentRun | None]:
    """A task for ``agent_id`` (none: Claude Code, or Codex when only it is connected),
    started; the run is None while the task waits in line for its busy agent."""
    if agent_id is None:
        agent_id = (await default_agent(db, user_id)).id
    service = TaskService(db, queue, settings)
    task = await service.create(
        user_id,
        TaskCreate(
            title=title,
            description=description,
            agent_id=agent_id,
            start=False,
            attachment_ids=attachment_ids or [],
        ),
    )
    return await service.start(user_id, task.id, conversation_id=conversation_id)


class AgentService:
    def __init__(
        self, db: AsyncSession, queue: TaskEnqueuer | None, settings: Settings | None = None
    ) -> None:
        self.db = db
        self.queue = queue
        self.settings = settings
        self.tasks = TaskService(db, queue)
        self.audit = AuditService(db)

    async def get(self, user_id: uuid.UUID, agent_id: uuid.UUID) -> Agent:
        agent = await self.db.get(Agent, agent_id)
        if agent is None or agent.user_id != user_id:
            raise NotFound("Agent not found.")
        return agent

    async def list_agents(self, user_id: uuid.UUID) -> list[Agent]:
        return await ensure_cli_agents(self.db, user_id)

    async def set_model(
        self, user_id: uuid.UUID, agent_id: uuid.UUID, data: AgentModelUpdate
    ) -> Agent:
        """The model the agent works with: one of its own CLI's models (or null = the first)."""
        agent = await lock_agent(self.db, agent_id)
        if agent.user_id != user_id or agent.archived_at is not None:
            raise NotFound("Agent not found.")
        if data.model_config_id is not None and data.model_config_id not in {
            m.id for m in await cli_models(self.db, user_id, agent.runtime)
        }:
            raise ModelUnavailable("Choose one of this agent's models.")
        if agent.model_config_id == data.model_config_id:
            return agent
        agent.model_config_id = data.model_config_id
        agent.config_version += 1
        await self.db.flush()
        await bus.emit(
            self.db,
            user_id=user_id,
            type="agent.updated",
            agent_id=agent.id,
            payload={"changed": ["model_config_id"], "agent": agent_payload(agent)},
        )
        await self.audit.record(
            "agent.updated",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="agent",
            resource_id=str(agent.id),
            details={"changed": ["model_config_id"]},
        )
        await bus.commit(self.db)
        await self.db.refresh(agent)
        return agent

    async def remove_standing_approval(
        self, user_id: uuid.UUID, agent_id: uuid.UUID, rule_id: str
    ) -> Agent:
        """The owner takes back a «больше не спрашивать»: this kind of action asks again."""
        from app.tools import standing

        agent = await lock_agent(self.db, agent_id)
        if agent.user_id != user_id:
            raise NotFound("Agent not found.")
        gone = standing.remove(agent, rule_id)
        if gone is None:
            raise NotFound("This permission is not there any more.")
        agent.config_version += 1
        await bus.emit(
            self.db,
            user_id=user_id,
            type="agent.updated",
            agent_id=agent.id,
            payload={"changed": ["standing_approvals"], "agent": agent_payload(agent)},
        )
        await self.audit.record(
            "agent.standing_approval_removed",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="agent",
            resource_id=str(agent.id),
            details={"tool": gone.get("tool"), "scope": gone.get("scope", "")},
        )
        await bus.commit(self.db)
        return agent

    # --- run control ---------------------------------------------------------------------

    async def run(
        self, user_id: uuid.UUID, agent_id: uuid.UUID, req: AgentRunRequest
    ) -> tuple[Task, AgentRun | None]:
        """Give the agent a task; a busy agent takes it when free (run None meanwhile)."""
        await ensure_engine_running(self.db, user_id)
        agent = await self.get(user_id, agent_id)
        if agent.archived_at is not None:
            raise InvalidTransition("This agent is no longer in moloko.")
        if req.task_id is not None:
            task = await self.tasks.get(user_id, req.task_id)
            if task.agent_id not in (None, agent.id):
                raise InvalidTransition("This task is assigned to another agent.")
            if task.agent_id is None:
                task.agent_id = agent.id
                await bus.commit(self.db)
        else:
            if not req.title:
                raise InvalidTransition("Give the task a title.")
            task = await self.tasks.create(
                user_id,
                TaskCreate(
                    title=req.title, description=req.description, agent_id=agent.id, start=False
                ),
            )
        return await self.tasks.start(user_id, task.id)

    async def _lock_with_task(self, agent_id: uuid.UUID) -> tuple[Agent, Task | None]:
        """The agent and its current task, both locked — the task first (engine.py: lock
        order). An agent that took another task in between is looked up again."""
        while True:
            task_id = (
                await self.db.execute(select(Agent.current_task_id).where(Agent.id == agent_id))
            ).scalar_one_or_none()
            task = await lock_task(self.db, task_id) if task_id else None
            agent = await lock_agent(self.db, agent_id)
            if agent.current_task_id == task_id:
                return agent, task
            await self.db.rollback()

    async def pause(self, user_id: uuid.UUID, agent_id: uuid.UUID) -> Agent:
        agent, task = await self._lock_with_task(agent_id)
        if agent.user_id != user_id:
            raise NotFound("Agent not found.")
        if AgentStatus(agent.status) not in ACTIVE_AGENT:
            raise InvalidTransition("Only a working agent can be paused.")
        await set_agent_status(self.db, agent, AgentStatus.PAUSED, reason="paused_by_user")
        # A task waiting for an approval keeps waiting for it; once answered, the worker parks
        # it as paused too (executor._claim) until resume.
        if task is not None and TaskStatus(task.status) in (TaskStatus.RUNNING, TaskStatus.QUEUED):
            run = await self.db.get(AgentRun, task.run_id) if task.run_id else None
            await set_task_status(self.db, task, TaskStatus.WAITING, reason="paused", run=run)
        await self.audit.record(
            "agent.paused",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="agent",
            resource_id=str(agent.id),
        )
        await bus.commit(self.db)
        return agent

    async def resume(self, user_id: uuid.UUID, agent_id: uuid.UUID) -> Agent:
        await ensure_engine_running(self.db, user_id)
        agent, task = await self._lock_with_task(agent_id)
        if agent.user_id != user_id:
            raise NotFound("Agent not found.")
        if AgentStatus(agent.status) == AgentStatus.PAUSED:
            await set_agent_status(
                self.db,
                agent,
                AgentStatus(agent.paused_from or AgentStatus.WORKING),
                reason="resumed_by_user",
            )
        elif not (task is not None and TaskStatus(task.status) == TaskStatus.WAITING):
            raise InvalidTransition("This agent is not paused or waiting.")
        requeue = False
        if task is not None and TaskStatus(task.status) == TaskStatus.WAITING:
            run = await self.db.get(AgentRun, task.run_id) if task.run_id else None
            await set_task_status(self.db, task, TaskStatus.QUEUED, reason="resumed", run=run)
            requeue = True
        await self.audit.record(
            "agent.resumed",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="agent",
            resource_id=str(agent.id),
        )
        await bus.commit(self.db)
        if requeue and task is not None and self.queue is not None:
            await self.queue.enqueue_task(task.id)
        return agent

    async def stop(self, user_id: uuid.UUID, agent_id: uuid.UUID) -> Agent:
        agent, task = await self._lock_with_task(agent_id)
        if agent.user_id != user_id:
            raise NotFound("Agent not found.")
        if task is not None and TaskStatus(task.status) not in (
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        ):
            await self.tasks._cancel_tree(task, "agent_stopped")
        elif agent_transition_allowed(
            AgentStatus(agent.status),
            AgentStatus.IDLE,
            agent_type=AgentType(agent.agent_type),
            paused_from=AgentStatus(agent.paused_from) if agent.paused_from else None,
        ):
            await release_agent(self.db, agent, to=AgentStatus.IDLE, reason="agent_stopped")
        await self.audit.record(
            "agent.stopped",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="agent",
            resource_id=str(agent.id),
        )
        await bus.commit(self.db)
        await after_cancel(self.db, self.queue, user_id)
        await self.db.refresh(agent)
        return agent
