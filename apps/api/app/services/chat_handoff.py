"""The chat hands work to the agents by itself (owner's decision 2026-11-03: a simple
question gets a quick answer from the model, work becomes a task by itself).

The chat model is told what the agents can do; when the owner's message asks for such work,
it answers only with ``HANDOFF_MARKER``. That answer is never shown: the message goes to
Claude Code (or Codex when only Codex is connected) as a task linked to the chat (its final
answer is posted back into the chat), and the owner's message links to the agents' work: the
web shows «Передаю агентам: <title>» there, with the task's cancel.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.engine import lock_task, task_payload
from app.core.config import Settings
from app.core.errors import NotFound
from app.events import bus
from app.models.agent import AgentRun
from app.models.chat import Attachment, Conversation, Message
from app.models.task import Task
from app.providers.base import ChatRequest, ChatResult
from app.providers.mock_provider import last_user_text, register_scripted_handler
from app.tasks.queue import TaskEnqueuer

logger = logging.getLogger("moloko.chat")

HANDOFF_MARKER = "[[agents]]"

HANDOFF_INSTRUCTION = (
    "You are the chat of the owner's AI office; its agents do real work (code, files, GitHub, "
    "commands, tests, websites, multi-step jobs). When the owner's latest message asks for "
    f"such work to be done, not only explained, reply with exactly {HANDOFF_MARKER} and "
    "nothing else: it goes to the agents as a task. Answer everything else yourself."
)


@dataclass(frozen=True)
class Handoff:
    """What a chat answer needs to hand its question to the agents."""

    queue: TaskEnqueuer | None
    content: str
    title_chars: int
    attachment_ids: tuple[uuid.UUID, ...] = ()  # the message's files go with it


def wants_agents(text: str) -> bool:
    """The model's answer asks to hand the message to the agents: it starts or ends with the
    marker (Claude Code often writes a sentence before it)."""
    text = text.strip()
    return text.startswith(HANDOFF_MARKER) or text.endswith(HANDOFF_MARKER)


def without_marker(text: str) -> str:
    """An answer as the owner may see it: never with the marker."""
    return text.replace(HANDOFF_MARKER, "").strip() if HANDOFF_MARKER in text else text


async def hand_to_agents(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    answer_id: uuid.UUID,
    handoff: Handoff,
    settings: Settings | None = None,
) -> tuple[uuid.UUID, uuid.UUID | None]:
    """Give the owner's message to the agent; the marker answer is removed and the owner's
    message links to the run. Returns (task id, run id — None while the task waits in line
    for its agent); raises when the agents cannot take it (engine stopped)."""
    from app.services.agents import start_task
    from app.services.chat import make_title

    async with sessionmaker() as db:
        task, run = await start_task(
            db,
            handoff.queue,
            user_id,
            title=make_title(handoff.content, handoff.title_chars),
            description=handoff.content,
            conversation_id=conversation_id,
            attachment_ids=list(handoff.attachment_ids),
            settings=settings,
        )
        answer = await db.get(Message, answer_id)
        question = None
        if answer is not None:
            question = (
                await db.execute(
                    select(Message.id)
                    .where(
                        Message.conversation_id == conversation_id,
                        Message.role == "user",
                        Message.created_at < answer.created_at,
                    )
                    .order_by(Message.created_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        if question is not None and run is not None:
            await db.execute(
                update(Message).where(Message.id == question).values(agent_run_id=run.id)
            )
        elif question is not None:
            await link_when_started(db, task, question)
        await db.execute(delete(Message).where(Message.id == answer_id))
        await bus.emit(
            db,
            user_id=user_id,
            type="chat.message_completed",
            payload={
                "conversation_id": str(conversation_id),
                "handed_off": {"message_id": str(answer_id), "task_id": str(task.id)},
            },
        )
        await bus.commit(db)
    logger.info("chat_handed_off", extra={"task_id": str(task.id), "queued": run is None})
    return task.id, run.id if run is not None else None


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
    """Chat → agents: the question is saved in the chat (with the files attached to it),
    Claude Code (or the agent ``agent_id``: «@Codex …») takes it — the files copied into its
    task's inbox/, the pictures for its model — and the final answer is posted back into the
    conversation when the run ends (runtimes/chat_report.py). The run is None while the task
    waits in line (the message links to it then)."""
    from app.services.agents import start_task
    from app.services.chat import DEFAULT_TITLE, GenerationInProgress, make_title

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
    task, run = await start_task(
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
    """A hand-off waiting in line: the chat message gets the run once it starts. Until then the
    chat finds the task by this link (the clients get it with the task)."""
    locked = await lock_task(db, task.id)
    if locked.run_id is None:
        locked.extra = {**(locked.extra or {}), "chat_message_id": str(message_id)}
        await bus.emit(
            db,
            user_id=locked.user_id,
            type="task.updated",
            agent_id=locked.agent_id,
            task_id=locked.id,
            payload={"changed": ["extra"], "task": task_payload(locked)},
        )
    else:  # it started meanwhile
        await db.execute(
            update(Message).where(Message.id == message_id).values(agent_run_id=locked.run_id)
        )


def _scripted(req: ChatRequest) -> ChatResult | None:
    """Mock provider: ``[[mock:work]]`` in a chat message is work for the agents."""
    if req.system and HANDOFF_MARKER in req.system and "[[mock:work]]" in last_user_text(req):
        return ChatResult(text=HANDOFF_MARKER, model=req.model)
    return None


register_scripted_handler(_scripted)
