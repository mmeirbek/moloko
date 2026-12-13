"""``memory_save``: the agent writes a note to its own memory (spec 17). ``write`` category,
so a supervised agent needs approval. Saved as data like any memory, ``created_by=agent``."""

from __future__ import annotations

from typing import Any

from app.agents.state import AgentType, MemoryType
from app.models.memory import Memory, MemoryRevision
from app.services import owner_settings
from app.services.audit import AuditService
from app.tools.base import (
    BaseTool,
    OperationInfo,
    ScopeError,
    ToolCategory,
    ToolContext,
    ToolOutput,
    object_schema,
    string_prop,
)


class MemorySave(BaseTool):
    name = "memory_save"
    title = "Remember"
    description = (
        "Save a short note to your own memory for future tasks (facts, preferences, decisions)."
    )
    group = "memory"
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {
            "title": string_prop("Short title", maxLength=200),
            "content": string_prop("What to remember"),
        },
        ["title", "content"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        if ctx.agent.agent_type == AgentType.SUBAGENT.value:
            raise ScopeError("subagents have no memory of their own")
        if len(args["content"]) > ctx.settings.memory_entry_max_chars:
            raise ScopeError(f"at most {ctx.settings.memory_entry_max_chars} characters")

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(
            summary=f"Remember: {args['title']}",
            resources=["agent memory"],
            consequences="The note is added to this agent's memory and used in its future tasks.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        async with ctx.sessionmaker() as db:
            memory = Memory(
                user_id=ctx.user_id,
                agent_id=ctx.agent.id,
                memory_type=MemoryType.AGENT.value,
                title=args["title"].strip()[:200],
                content=args["content"].strip(),
                revision=1,
                created_by="agent",
            )
            db.add(memory)
            await db.flush()
            db.add(
                MemoryRevision(
                    memory_id=memory.id,
                    user_id=ctx.user_id,
                    revision=1,
                    memory_type=memory.memory_type,
                    agent_id=memory.agent_id,
                    project=None,
                    title=memory.title,
                    content=memory.content,
                    pinned=False,
                    changed_by="agent",
                )
            )
            await AuditService(db).record(
                "memory.created",
                "success",
                actor_type="agent",
                actor_id=ctx.agent.id,
                user_id=ctx.user_id,
                resource_type="memory",
                resource_id=str(memory.id),
                details={"type": memory.memory_type, "agent_id": str(ctx.agent.id)},
            )
            await db.commit()
        return ToolOutput(f"Saved to memory: {args['title']}")


class ProfileUpdate(BaseTool):
    """Sprint 12: an agent keeps the owner's profile current (``write``: a supervised agent
    needs approval). A block the owner locked is never changed."""

    name = "profile_update"
    title = "Update the owner's profile"
    description = (
        "Update one part of the owner's profile (always shown to you as <profile>): "
        "about, goals, projects, skills or help_style. Use it when you learn something "
        "lasting about the owner. mode=append adds a line; mode=replace rewrites the part."
    )
    group = "memory"
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {
            "block": {
                "type": "string",
                "enum": ["about", "goals", "projects", "skills", "help_style"],
                "description": "Which part of the profile",
            },
            "mode": {"type": "string", "enum": ["append", "replace"], "description": "How"},
            "text": string_prop("The new text (replace) or the line to add (append)"),
        },
        ["block", "mode", "text"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        if ctx.agent.agent_type == AgentType.SUBAGENT.value:
            raise ScopeError("subagents cannot change the owner's profile")
        async with ctx.sessionmaker() as db:
            on = (await owner_settings.effective(db, ctx.user_id, ctx.settings)).profile_enabled
        if not on:
            raise ScopeError("the owner's profile is switched off")
        if len(args["text"]) > ctx.settings.profile_block_max_chars:
            raise ScopeError(f"at most {ctx.settings.profile_block_max_chars} characters")

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(
            summary=f"Profile → {args['block']}: {args['mode']}",
            resources=["owner profile"],
            consequences="The owner's profile, shown to the chat and every agent, changes.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        from app.memory.profile import ProfileLocked, ProfileTooLong, ensure_blocks, write_block

        async with ctx.sessionmaker() as db:
            blocks = await ensure_blocks(db, ctx.user_id, for_update=True)
            block = blocks[args["block"]]
            text = args["text"].strip()
            if args["mode"] == "append" and block.content:
                text = f"{block.content}\n{text}"
            try:
                changed = write_block(db, block, text, by="agent", settings=ctx.settings)
            except ProfileLocked:
                return ToolOutput("The owner locked this part of the profile.", is_error=True)
            except ProfileTooLong as exc:
                return ToolOutput(f"Too long: {exc.message} Shorten it.", is_error=True)
            if changed:
                await AuditService(db).record(
                    "profile.updated",
                    "success",
                    actor_type="agent",
                    actor_id=ctx.agent.id,
                    user_id=ctx.user_id,
                    resource_type="profile",
                    resource_id=args["block"],
                    details={"mode": args["mode"]},
                )
            await db.commit()
        return ToolOutput("Profile updated." if changed else "Nothing changed.")


MEMORY_TOOLS: tuple[BaseTool, ...] = (MemorySave(), ProfileUpdate())


class SkillList(BaseTool):
    """Sprint 17: the owner's skills (how-tos), names and one-line descriptions."""

    name = "skill_list"
    title = "List skills"
    description = (
        "List the owner's saved skills (reusable how-tos for recurring work). Read one with "
        "skill_read before doing that kind of work."
    )
    group = "memory"
    category = ToolCategory.READ
    input_schema = object_schema({}, [])

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        from sqlalchemy import select

        from app.ide.skills import ensure_builtin_skills
        from app.models.ide import Skill

        async with ctx.sessionmaker() as db:
            await ensure_builtin_skills(db, ctx.user_id)
            rows = (
                await db.execute(
                    select(Skill.name, Skill.description)
                    .where(Skill.user_id == ctx.user_id, Skill.enabled.is_(True))
                    .order_by(Skill.name)
                )
            ).all()
        if not rows:
            return ToolOutput("No skills saved yet.")
        return ToolOutput("\n".join(f"- {n}: {d}" for n, d in rows))


class SkillRead(BaseTool):
    name = "skill_read"
    title = "Read a skill"
    description = "Read one of the owner's skills by name (see skill_list) and follow it."
    group = "memory"
    category = ToolCategory.READ
    input_schema = object_schema({"name": string_prop("The skill's name", maxLength=64)}, ["name"])

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        from sqlalchemy import select

        from app.ide.skills import ensure_builtin_skills
        from app.models.ide import Skill

        async with ctx.sessionmaker() as db:
            await ensure_builtin_skills(db, ctx.user_id)
            skill = (
                await db.execute(
                    select(Skill).where(
                        Skill.user_id == ctx.user_id,
                        Skill.name == args["name"].strip(),
                        Skill.enabled.is_(True),
                    )
                )
            ).scalar_one_or_none()
        if skill is None:
            return ToolOutput("No such skill. Use skill_list.", is_error=True)
        return ToolOutput(f"# Skill: {skill.name}\n{skill.description}\n\n{skill.body}")


MEMORY_TOOLS = (*MEMORY_TOOLS, SkillList(), SkillRead())
