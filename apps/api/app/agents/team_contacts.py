"""Who may talk to whom, and when a question may not be asked (app/agents/team.py).

A persistent agent may contact another persistent agent of the same owner when BOTH
``contacts`` settings allow it ({} = everyone, a list of ids, or nobody); the Orchestrator is
never a contact. A question is refused past AGENT_ASK_MAX_HOPS, in a cycle, past
AGENT_ASKS_PER_TASK, or when the receiver waits — directly or through others — for the asker.
Refusals are stored without content and audited.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.state import (
    ACTIVE_TASK,
    AgentType,
    TaskType,
)
from app.core.config import Settings
from app.models.agent import Agent
from app.models.agent_message import AgentMessage
from app.models.task import Task
from app.services.audit import AuditService

# Why a message was not delivered (stored in agent_messages.error, shown to the model).
REFUSALS: dict[str, str] = {
    "self": "an agent cannot message itself",
    "different_owner": "that agent belongs to someone else",
    "agent_unavailable": "that agent was deleted or has finished its work",
    "orchestrator": "the Orchestrator is not a contact: it hands out work through its plan",
    "not_a_colleague": "only the owner's own agents can be contacted",
    "not_in_contacts": "that agent is not in your contacts (the owner's setting)",
    "receiver_refuses": "that agent does not accept messages from you (the owner's setting)",
    "cycle": "that agent is already part of this chain of questions (it asked you, "
    "directly or through others)",
    "too_many_hops": "the chain of questions is too long",
    "too_many_asks": "this task has already asked as many questions as allowed",
    "deadlock": "that agent is waiting for an answer from you (directly or through others); "
    "asking it now would block you both",
}


class Refused(Exception):
    def __init__(self, code: str, detail: str | None = None) -> None:
        self.code = code
        self.detail = detail
        super().__init__(code)

    @property
    def text(self) -> str:
        return REFUSALS.get(self.code, self.code) + (f" ({self.detail})" if self.detail else "")


# --- contacts -------------------------------------------------------------------------------


def contacts_of(agent: Agent) -> tuple[str, set[str]]:
    """(mode, ids). Stored compactly: {} = everyone."""
    raw = agent.contacts or {}
    mode = raw.get("mode", "all")
    if mode not in ("all", "list", "none"):
        mode = "none"  # never widen access on a value we do not understand
    ids = {str(i) for i in raw.get("agent_ids") or []} if mode == "list" else set()
    return mode, ids


def allows(agent: Agent, other: Agent) -> bool:
    mode, ids = contacts_of(agent)
    return mode == "all" or (mode == "list" and str(other.id) in ids)


def contact_problem(sender: Agent, receiver: Agent) -> str | None:
    """None when ``sender`` may message ``receiver``; otherwise a REFUSALS code."""
    if sender.id == receiver.id:
        return "self"
    if sender.user_id != receiver.user_id:
        return "different_owner"
    if receiver.archived_at is not None:
        return "agent_unavailable"
    if AgentType.ORCHESTRATOR.value in (sender.agent_type, receiver.agent_type):
        return "orchestrator"
    if AgentType.AUTONOMOUS.value != sender.agent_type or (
        receiver.agent_type != AgentType.AUTONOMOUS.value
    ):
        return "not_a_colleague"  # (old temporary subagents included)
    if not allows(sender, receiver):
        return "not_in_contacts"
    if not allows(receiver, sender):
        return "receiver_refuses"
    return None


def _pool(query: Any, agent: Agent) -> Any:
    return query.where(Agent.agent_type == AgentType.AUTONOMOUS.value)


async def colleagues(db: AsyncSession, agent: Agent) -> list[Agent]:
    """Everyone ``agent`` may contact right now."""
    query = select(Agent).where(
        Agent.user_id == agent.user_id, Agent.archived_at.is_(None), Agent.id != agent.id
    )
    rows = (await db.execute(_pool(query, agent).order_by(Agent.name, Agent.id))).scalars()
    return [a for a in rows if contact_problem(agent, a) is None]


async def find_agent(db: AsyncSession, sender: Agent, ref: str) -> Agent | None:
    """A colleague by id or by name (case-insensitive); the sender's own pool first."""
    ref = (ref or "").strip()
    if not ref:
        return None
    try:
        agent = await db.get(Agent, uuid.UUID(ref))
    except ValueError:
        agent = None
    if agent is not None:
        return agent if agent.user_id == sender.user_id else None
    query = select(Agent).where(
        Agent.user_id == sender.user_id,
        Agent.archived_at.is_(None),
        func.lower(Agent.name) == ref.lower(),
    )
    candidates = list((await db.execute(query.order_by(Agent.created_at))).scalars())
    preferred = [a for a in candidates if contact_problem(sender, a) is None]
    found = preferred or candidates
    return found[0] if found else None


# --- asking: limits ---------------------------------------------------------------------------


def chain_of(task: Task) -> list[str]:
    """Agents that asked along the way to this task (root first); [] for an ordinary task."""
    if task.task_type != TaskType.CONSULT.value:
        return []
    return [str(i) for i in ((task.extra or {}).get("ask") or {}).get("chain") or []]


async def waits_for(db: AsyncSession, start: Agent, target_id: uuid.UUID) -> bool:
    """True when ``start`` waits — directly or through others — for an answer that only
    ``target_id`` can give (its current task has an open question to it, …)."""
    seen: set[uuid.UUID] = set()
    frontier = [start.id]
    while frontier:
        agent_id = frontier.pop()
        if agent_id in seen:
            continue
        seen.add(agent_id)
        current = (
            await db.execute(select(Agent.current_task_id).where(Agent.id == agent_id))
        ).scalar_one_or_none()
        if current is None:
            continue
        rows = await db.execute(
            select(Task.agent_id).where(
                Task.parent_task_id == current,
                Task.task_type == TaskType.CONSULT.value,
                Task.status.in_([s.value for s in ACTIVE_TASK]),
            )
        )
        for receiver_id in rows.scalars():
            if receiver_id is None:
                continue
            if receiver_id == target_id:
                return True
            frontier.append(receiver_id)
    return False


async def check_ask(
    db: AsyncSession, settings: Settings, asker: Agent, asker_task: Task, receiver: Agent
) -> None:
    """Raise ``Refused`` when this question may not be asked."""
    problem = contact_problem(asker, receiver)
    if problem:
        raise Refused(problem)
    chain = [*chain_of(asker_task), str(asker.id)]
    if str(receiver.id) in chain:
        raise Refused("cycle")
    if len(chain) > settings.agent_ask_max_hops:
        raise Refused("too_many_hops", f"at most {settings.agent_ask_max_hops} in a row")
    asked = (
        await db.execute(
            select(func.count())
            .select_from(Task)
            .where(Task.parent_task_id == asker_task.id, Task.task_type == TaskType.CONSULT.value)
        )
    ).scalar_one()
    if asked >= settings.agent_asks_per_task:
        raise Refused("too_many_asks", f"at most {settings.agent_asks_per_task}")
    if await waits_for(db, receiver, asker.id):
        raise Refused("deadlock")


async def record_refusal(
    db: AsyncSession,
    *,
    sender: Agent,
    receiver: Agent,
    code: str,
    message_type: str,
    task_id: uuid.UUID | None,
    run_id: uuid.UUID | None,
) -> None:
    """A refused delivery is kept (without its content) and audited — never silently lost."""
    db.add(
        AgentMessage(
            user_id=sender.user_id,
            run_id=run_id or uuid.uuid4(),
            sender_agent_id=sender.id,
            receiver_agent_id=receiver.id,
            task_id=task_id,
            message_type=message_type,
            content={},
            status="refused",
            error=code,
        )
    )
    await AuditService(db).record(
        "agent.message_refused",
        "denied",
        actor_type="agent",
        actor_id=sender.id,
        user_id=sender.user_id,
        resource_type="agent",
        resource_id=str(receiver.id),
        details={"reason": code, "kind": message_type},
    )
