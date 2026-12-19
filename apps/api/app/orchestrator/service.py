"""Starting orchestrated runs and reading run trees (task page, chat hand-off)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.engine import agent_payload, lock_task
from app.agents.state import ACTIVE_TASK, AgentStatus, AgentType, TaskType
from app.core.config import Settings
from app.core.errors import NotFound
from app.events import bus
from app.models.agent import Agent, AgentRun
from app.models.agent_message import AgentMessage
from app.models.chat import Attachment, Conversation, Message
from app.models.task import Task
from app.orchestrator.scheduler import tree_tasks
from app.services.audit import AuditService
from app.services.chat import DEFAULT_TITLE, GenerationInProgress, make_title
from app.services.tasks import TaskService
from app.tasks.queue import TaskEnqueuer

ORCHESTRATOR_NAME = "Orchestrator"


async def ensure_orchestrator(db: AsyncSession, user_id: uuid.UUID) -> Agent:
    existing = (
        await db.execute(
            select(Agent)
            .where(
                Agent.user_id == user_id,
                Agent.agent_type == AgentType.ORCHESTRATOR.value,
                Agent.archived_at.is_(None),
            )
            .order_by(Agent.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    agent = Agent(
        user_id=user_id,
        name=ORCHESTRATOR_NAME,
        description="Splits complex tasks and hands the parts to the agents of the office.",
        agent_type=AgentType.ORCHESTRATOR.value,
        system_prompt="",
        autonomy_level="supervised",
        allowed_tools=[],
        permissions={},
        status=AgentStatus.IDLE.value,
        limits={},
        memory_settings={},
        runtime="orchestrator",
    )
    db.add(agent)
    await db.flush()
    await db.refresh(agent)
    await bus.emit(
        db,
        user_id=user_id,
        type="agent.created",
        agent_id=agent.id,
        payload={"agent": agent_payload(agent)},
    )
    await AuditService(db).record(
        "agent.created",
        "success",
        actor_type="system",
        user_id=user_id,
        resource_type="agent",
        resource_id=str(agent.id),
        details={"name": agent.name, "type": agent.agent_type},
    )
    await bus.commit(db)
    return agent


async def start_orchestrated_run(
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
    """The Orchestrator's task (or, with ``agent_id``, that agent's own task: «@Кодер …» in
    the chat), started; the run is None while the task waits in line."""
    if agent_id is None:
        agent_id = (await ensure_orchestrator(db, user_id)).id
    service = TaskService(db, queue, settings)
    from app.schemas.tasks import TaskCreate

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


async def hand_off_chat(
    db: AsyncSession,
    queue: TaskEnqueuer | None,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    content: str,
    *,
    title_chars: int,
    attachment_ids: list[uuid.UUID] | None = None,
    settings: Settings | None = None,
    agent_id: uuid.UUID | None = None,
) -> tuple[Message, Task, AgentRun | None]:
    """Chat → agents: the question is saved in the chat (with the files attached to it), the
    Orchestrator (or the agent ``agent_id``: «@Кодер …») takes it — the files copied into
    its task's inbox/, the pictures for its model — and the final answer is posted back into
    the conversation when the run ends (runtimes/chat_report.py). The run is None while the
    task waits in line (the message links to it then)."""
    conv = (
        await db.execute(
            select(Conversation).where(Conversation.id == conversation_id).with_for_update()
        )
    ).scalar_one_or_none()
    if conv is None or conv.user_id != user_id:
        raise NotFound("Conversation not found.")
    busy = await db.execute(
        select(Message.id)
        .where(Message.conversation_id == conversation_id, Message.status == "streaming")
        .limit(1)
    )
    if busy.first() is not None:
        raise GenerationInProgress()
    files = await _chat_files(db, user_id, conversation_id, attachment_ids or [])
    title = make_title(content, title_chars)
    if conv.title == DEFAULT_TITLE:
        conv.title = title
    now = datetime.now(UTC)
    conv.last_message_at = now
    await db.commit()
    task, run = await start_orchestrated_run(
        db,
        queue,
        user_id,
        title=title,
        description=content,
        conversation_id=conversation_id,
        attachment_ids=[a.id for a in files],
        settings=settings,
        agent_id=agent_id,
    )
    message = Message(
        conversation_id=conversation_id,
        user_id=user_id,
        role="user",
        content=content,
        status="completed",
        agent_run_id=run.id if run is not None else None,
        created_at=now,
        completed_at=now,
    )
    db.add(message)
    await db.flush()
    for attachment in files:  # shown with the message in the chat (if not sent before)
        if attachment.message_id is None:
            attachment.message_id = message.id
    if run is None:
        await link_when_started(db, task, message.id)
    await db.commit()
    return message, task, run


async def _chat_files(
    db: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID, ids: list[uuid.UUID]
) -> list[Attachment]:
    """Files of this chat: uploaded for this message, or sent before with the message that is
    handed over again («Передать агентам» under a long request)."""
    if not ids:
        return []
    rows = (
        (
            await db.execute(
                select(Attachment).where(
                    Attachment.id.in_(ids),
                    Attachment.user_id == user_id,
                    Attachment.conversation_id == conversation_id,
                )
            )
        )
        .scalars()
        .all()
    )
    if len(rows) != len(set(ids)):
        raise NotFound("File not found.")
    order = {i: n for n, i in enumerate(ids)}
    return sorted(rows, key=lambda a: order[a.id])


async def link_when_started(db: AsyncSession, task: Task, message_id: uuid.UUID) -> None:
    """A hand-off waiting in line: the chat message gets the run once it starts."""
    locked = await lock_task(db, task.id)
    if locked.run_id is None:
        locked.extra = {**(locked.extra or {}), "chat_message_id": str(message_id)}
    else:  # it started meanwhile
        await db.execute(
            update(Message).where(Message.id == message_id).values(agent_run_id=locked.run_id)
        )


async def get_run(db: AsyncSession, user_id: uuid.UUID, run_id: uuid.UUID) -> AgentRun:
    run = await db.get(AgentRun, run_id)
    if run is None or run.user_id != user_id:
        raise NotFound("Run not found.")
    return run


async def run_tree(
    db: AsyncSession, run: AgentRun
) -> tuple[list[Agent], list[Task], list[AgentMessage]]:
    """The plan's parts, the agents doing them, and what they sent each other."""
    tasks = await tree_tasks(db, run.id)
    ids = {t.agent_id for t in tasks if t.agent_id}
    agents = (
        list(
            (
                await db.execute(select(Agent).where(Agent.id.in_(ids)).order_by(Agent.created_at))
            ).scalars()
        )
        if ids
        else []
    )
    messages = list(
        (
            await db.execute(
                select(AgentMessage)
                .where(AgentMessage.run_id == run.id)
                .order_by(AgentMessage.created_at)
            )
        ).scalars()
    )
    return agents, tasks, messages


async def list_orchestrated_runs(
    db: AsyncSession, user_id: uuid.UUID, *, active_only: bool, limit: int
) -> list[AgentRun]:
    query = (
        select(AgentRun)
        .join(Agent, Agent.id == AgentRun.agent_id)
        .join(Task, Task.id == AgentRun.task_id)
        .where(
            AgentRun.user_id == user_id,
            Agent.agent_type == AgentType.ORCHESTRATOR.value,
            Task.task_type == TaskType.USER.value,
        )
    )
    if active_only:
        query = query.where(AgentRun.status.in_([s.value for s in ACTIVE_TASK]))
    return list(
        (await db.execute(query.order_by(AgentRun.created_at.desc()).limit(limit))).scalars()
    )
