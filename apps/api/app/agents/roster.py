"""The owner's two agents: Claude Code and Codex (owner's decision 2026-12-20: no own agents,
no Orchestrator). Every owner has both; the chat, schedules, the IDE bridge and «start over»
of an old task give work to them."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.engine import agent_payload
from app.agents.state import AgentStatus, AgentType
from app.events import bus
from app.models.agent import Agent
from app.models.provider import ModelConfig, Provider

# runtime → name, in the order the chat hands work to them (the first one connected).
CLI_AGENTS: dict[str, str] = {"claude_code": "Claude Code", "codex": "Codex"}


async def ensure_cli_agents(db: AsyncSession, user_id: uuid.UUID) -> list[Agent]:
    """The owner's Claude Code and Codex agents, made the first time they are needed (the
    migration made them for owners that existed then). Commits when it adds one."""
    agents = await _cli_agents(db, user_id)
    if len(agents) == len(CLI_AGENTS):
        return agents
    have = {a.runtime for a in agents}
    for runtime, name in CLI_AGENTS.items():
        if runtime in have:
            continue
        # A concurrent request may add the same one: the partial unique index keeps one.
        added = await db.execute(
            insert(Agent)
            .values(
                user_id=user_id,
                name=name,
                agent_type=AgentType.AUTONOMOUS.value,
                runtime=runtime,
                status=AgentStatus.IDLE.value,
                # An agent CLI works with its own tools in its own container: only with full
                # access (tools/policy.check_cli_model). Merges and github_api still ask.
                full_access_since=datetime.now(UTC),
            )
            .on_conflict_do_nothing()
            .returning(Agent.id)
        )
        agent_id = added.scalar_one_or_none()
        if agent_id is None:
            continue
        agent = await db.get(Agent, agent_id)
        assert agent is not None
        await bus.emit(
            db,
            user_id=user_id,
            type="agent.created",
            agent_id=agent.id,
            payload={"agent": agent_payload(agent)},
        )
    await bus.commit(db)
    return await _cli_agents(db, user_id)


async def _cli_agents(db: AsyncSession, user_id: uuid.UUID) -> list[Agent]:
    rows = (
        await db.execute(
            select(Agent).where(
                Agent.user_id == user_id,
                Agent.runtime.in_(list(CLI_AGENTS)),
                Agent.archived_at.is_(None),
            )
        )
    ).scalars()
    order = list(CLI_AGENTS)
    return sorted(rows, key=lambda a: order.index(a.runtime))


async def cli_models(db: AsyncSession, user_id: uuid.UUID, runtime: str) -> list[ModelConfig]:
    """The owner's enabled models of this agent CLI, the owner's default first."""
    rows = await db.execute(
        select(ModelConfig)
        .join(Provider, ModelConfig.provider_id == Provider.id)
        .where(
            ModelConfig.user_id == user_id,
            ModelConfig.enabled.is_(True),
            Provider.enabled.is_(True),
            Provider.kind == runtime,
        )
        .order_by(ModelConfig.is_default.desc(), ModelConfig.created_at)
    )
    return list(rows.scalars())


async def default_agent(db: AsyncSession, user_id: uuid.UUID) -> Agent:
    """Who takes the chat's work: Claude Code, or Codex when only Codex is connected."""
    agents = await ensure_cli_agents(db, user_id)
    for agent in agents:
        if await cli_models(db, user_id, agent.runtime):
            return agent
    return agents[0]
