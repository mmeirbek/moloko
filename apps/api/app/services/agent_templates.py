"""Agent templates: the built-in ones (``app/agents/templates.py``) and the owner's own
("Save as template" on an agent's page).

An agent made from a built-in template remembers it; when moloko ships a newer version of
that template the owner can take its tools and instructions (``template_update``) or
decline it until the next change.

An own template keeps an agent's reusable configuration — name, description,
specialization, instructions, model, autonomy, tools and per-tool rules, limits, memory
settings and monthly budget. It does not keep the agent's memory entries, task history or
project workspace: a new agent from it starts with an empty memory and its own folders.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.engine import agent_payload, lock_agent
from app.agents.state import AgentType
from app.agents.templates import BY_KEY, TEMPLATES, fingerprint, localized
from app.core.config import Settings
from app.core.errors import Conflict, NotFound
from app.events import bus
from app.models.agent import Agent, SavedAgentTemplate
from app.schemas.agents import AgentTemplateOut, AgentTemplateUpdateOut
from app.services.audit import AuditService


class TemplateNameTaken(Conflict):
    code = "template_name_taken"
    message = "You already have a template with this name. Choose another name."


class TemplateLimitReached(Conflict):
    code = "template_limit_reached"
    message = "You have the maximum number of own templates. Delete one first."


class AgentNotTemplatable(Conflict):
    code = "agent_not_templatable"
    message = "Only your own persistent agents can be saved as a template."


class TemplateUpdateUnavailable(Conflict):
    code = "template_update_unavailable"
    message = "There is nothing new in this agent's template."


class TemplateChangedAgain(Conflict):
    code = "template_changed_again"
    message = "The template has changed again since you looked. Check what changes and retry."


def template_update_of(agent: Agent, locale: str) -> AgentTemplateUpdateOut:
    """What taking the agent's built-in template as it is today would change."""
    template = BY_KEY.get(agent.template_key or "")
    if template is None:
        return AgentTemplateUpdateOut(
            available=False,
            template=None,
            template_name=None,
            version=None,
            tools_added=[],
            tools_removed=[],
            prompt_changed=False,
            system_prompt=None,
        )
    current = list(agent.allowed_tools or [])
    added = [t for t in template.allowed_tools if t not in current]
    removed = [t for t in current if t not in template.allowed_tools]
    prompt_changed = agent.system_prompt != template.system_prompt
    version = fingerprint(template)
    return AgentTemplateUpdateOut(
        # Declined or taken: no offer until moloko ships a different version again.
        available=version != agent.template_version and bool(added or removed or prompt_changed),
        template=template.key,
        template_name=localized(template.names, locale),
        version=version,
        tools_added=added,
        tools_removed=removed,
        prompt_changed=prompt_changed,
        system_prompt=template.system_prompt,
    )


def builtin_out(locale: str) -> list[AgentTemplateOut]:
    return [
        AgentTemplateOut(
            key=t.key,
            source="builtin",
            id=None,
            name=localized(t.names, locale),
            description=localized(t.descriptions, locale),
            specialization=t.specialization,
            allowed_tools=list(t.allowed_tools),
            autonomy_level="supervised",
            model_config_id=None,
            monthly_budget_usd=None,
            created_at=None,
        )
        for t in TEMPLATES
    ]


def own_out(row: SavedAgentTemplate) -> AgentTemplateOut:
    return AgentTemplateOut(
        key=str(row.id),
        source="own",
        id=row.id,
        name=row.name,
        description=row.description,
        specialization=row.specialization or "",
        allowed_tools=list(row.allowed_tools or []),
        autonomy_level=row.autonomy_level,
        model_config_id=row.model_config_id,
        monthly_budget_usd=row.monthly_budget_usd,
        created_at=row.created_at,
    )


def parse_own_key(key: str) -> uuid.UUID | None:
    """An own template's key is its id; built-in keys are never UUIDs."""
    try:
        return uuid.UUID(key)
    except ValueError:
        return None


class AgentTemplateService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.audit = AuditService(db)

    async def list(self, user_id: uuid.UUID, locale: str) -> list[AgentTemplateOut]:
        """Built-in templates first, then the owner's own (newest first)."""
        own = (
            await self.db.execute(
                select(SavedAgentTemplate)
                .where(SavedAgentTemplate.user_id == user_id)
                .order_by(SavedAgentTemplate.created_at.desc(), SavedAgentTemplate.id)
            )
        ).scalars()
        return [*builtin_out(locale), *(own_out(r) for r in own)]

    async def get_own(self, user_id: uuid.UUID, template_id: uuid.UUID) -> SavedAgentTemplate:
        row = await self.db.get(SavedAgentTemplate, template_id)
        if row is None or row.user_id != user_id:
            raise NotFound("Template not found.")
        return row

    async def save_from_agent(
        self, user_id: uuid.UUID, agent_id: uuid.UUID, name: str | None
    ) -> SavedAgentTemplate:
        agent = await self.db.get(Agent, agent_id)
        if agent is None or agent.user_id != user_id or agent.archived_at is not None:
            raise NotFound("Agent not found.")
        if agent.agent_type != AgentType.AUTONOMOUS.value:
            raise AgentNotTemplatable()
        template_name = (name or "").strip() or agent.name
        await self._check_name(user_id, template_name)
        count = (
            await self.db.execute(
                select(func.count())
                .select_from(SavedAgentTemplate)
                .where(SavedAgentTemplate.user_id == user_id)
            )
        ).scalar_one()
        if count >= self.settings.agent_templates_max:
            raise TemplateLimitReached(details={"max": self.settings.agent_templates_max})
        row = SavedAgentTemplate(
            user_id=user_id,
            name=template_name,
            description=agent.description,
            specialization=agent.specialization,
            model_config_id=agent.model_config_id,
            system_prompt=agent.system_prompt,
            autonomy_level=agent.autonomy_level,
            allowed_tools=list(agent.allowed_tools or []),
            permissions=dict(agent.permissions or {}),
            limits=dict(agent.limits or {}),
            memory_settings=dict(agent.memory_settings or {}),
            monthly_budget_usd=agent.monthly_budget_usd,
            source_agent_id=agent.id,
        )
        self.db.add(row)
        try:
            await self.db.flush()
        except IntegrityError:  # the same name saved at the same moment
            await self.db.rollback()
            raise TemplateNameTaken(details={"field": "name", "name": template_name}) from None
        await self.db.refresh(row)
        await self.audit.record(
            "agent_template.saved",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="agent_template",
            resource_id=str(row.id),
            details={"name": row.name, "agent_id": str(agent.id)},
        )
        await bus.commit(self.db)
        return row

    async def delete(self, user_id: uuid.UUID, template_id: uuid.UUID) -> None:
        row = await self.get_own(user_id, template_id)
        details: dict[str, Any] = {"name": row.name}
        await self.db.delete(row)
        await self.audit.record(
            "agent_template.deleted",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="agent_template",
            resource_id=str(template_id),
            details=details,
        )
        await bus.commit(self.db)

    async def template_update(
        self, user_id: uuid.UUID, agent_id: uuid.UUID, locale: str
    ) -> AgentTemplateUpdateOut:
        agent = await self.db.get(Agent, agent_id)
        if agent is None or agent.user_id != user_id or agent.archived_at is not None:
            raise NotFound("Agent not found.")
        return template_update_of(agent, locale)

    async def apply_template_update(
        self, user_id: uuid.UUID, agent_id: uuid.UUID, version: str
    ) -> Agent:
        """The owner's explicit choice: the agent takes its template's tools and instructions
        as they are today. Everything else the owner set stays. New tools widen what the
        agent may do, so the change is audited with the exact tools added and removed."""
        from app.services.tools import ToolsService

        agent, diff = await self._pending_update(user_id, agent_id, version)
        template = BY_KEY[diff.template or ""]
        await ToolsService(self.db, self.settings).validate_names(
            user_id, list(template.allowed_tools)
        )
        changed = [
            *(["allowed_tools"] if diff.tools_added or diff.tools_removed else []),
            *(["system_prompt"] if diff.prompt_changed else []),
        ]
        agent.allowed_tools = list(template.allowed_tools)
        agent.system_prompt = template.system_prompt
        agent.template_version = diff.version
        agent.config_version += 1
        agent.updated_at = datetime.now(UTC)
        await bus.emit(
            self.db,
            user_id=user_id,
            type="agent.updated",
            agent_id=agent.id,
            payload={"changed": changed, "agent": agent_payload(agent)},
        )
        await self.audit.record(
            "agent.template_applied",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="agent",
            resource_id=str(agent.id),
            details={
                "template": template.key,
                "version": diff.version,
                "tools_added": diff.tools_added,
                "tools_removed": diff.tools_removed,
                "prompt_changed": diff.prompt_changed,
            },
        )
        await bus.commit(self.db)
        return agent

    async def decline_template_update(
        self, user_id: uuid.UUID, agent_id: uuid.UUID, version: str
    ) -> Agent:
        """Keep the agent as it is; the template is offered again after its next change."""
        agent, diff = await self._pending_update(user_id, agent_id, version)
        agent.template_version = diff.version
        await bus.emit(
            self.db,
            user_id=user_id,
            type="agent.updated",
            agent_id=agent.id,
            payload={"changed": ["template_version"], "agent": agent_payload(agent)},
        )
        await self.audit.record(
            "agent.template_declined",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="agent",
            resource_id=str(agent.id),
            details={"template": diff.template, "version": diff.version},
        )
        await bus.commit(self.db)
        return agent

    async def _pending_update(
        self, user_id: uuid.UUID, agent_id: uuid.UUID, version: str
    ) -> tuple[Agent, AgentTemplateUpdateOut]:
        agent = await lock_agent(self.db, agent_id)
        if agent.user_id != user_id or agent.archived_at is not None:
            raise NotFound("Agent not found.")
        diff = template_update_of(agent, "en")
        if not diff.available:
            raise TemplateUpdateUnavailable()
        if diff.version != version:
            raise TemplateChangedAgain(details={"version": diff.version})
        return agent, diff

    async def _check_name(self, user_id: uuid.UUID, name: str) -> None:
        clash = (
            await self.db.execute(
                select(SavedAgentTemplate.id).where(
                    SavedAgentTemplate.user_id == user_id, SavedAgentTemplate.name == name
                )
            )
        ).scalar_one_or_none()
        if clash is not None:
            raise TemplateNameTaken(
                details={"field": "name", "name": name, "template_id": str(clash)}
            )
