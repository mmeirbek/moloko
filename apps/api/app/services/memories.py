"""Memory records (spec 17): CRUD, change history, scope rules and access control."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.state import AgentType, MemoryType
from app.core.config import Settings
from app.core.errors import AppError, NotFound
from app.events import bus
from app.memory.chat_tools import mark_undone
from app.memory.context import MemoryContext, build_memory_context
from app.memory.learn import learning_enabled
from app.models.agent import Agent
from app.models.chat import Message
from app.models.memory import Memory, MemoryRevision
from app.schemas.memories import MemoryCreate, MemoryUpdate
from app.services.audit import AuditService

AGENT_SCOPED = {MemoryType.AGENT, MemoryType.TASK_CONTEXT, MemoryType.CONVERSATION_CONTEXT}


class InvalidMemory(AppError):
    status_code = 422
    code = "invalid_memory"
    message = "This memory entry is not valid."


class LearningOff(AppError):
    status_code = 403
    code = "learning_off"
    message = "Learning is off in Settings → Memory: moloko saves nothing new."


# Written without the owner in the loop, so the owner can undo it (``_undo``).
UNDOABLE_SOURCES = ("learned", "chat", "sleep", "ide")


class MemoryService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.audit = AuditService(db)

    async def _agent(self, user_id: uuid.UUID, agent_id: uuid.UUID) -> Agent:
        agent = await self.db.get(Agent, agent_id)
        if agent is None or agent.user_id != user_id or agent.archived_at is not None:
            raise NotFound("Agent not found.")
        return agent

    async def get(self, user_id: uuid.UUID, memory_id: uuid.UUID) -> Memory:
        memory = await self.db.get(Memory, memory_id)
        if memory is None or memory.user_id != user_id:
            raise NotFound("Memory not found.")
        return memory

    async def list_memories(
        self,
        user_id: uuid.UUID,
        *,
        agent_id: uuid.UUID | None,
        shared: bool | None,
        memory_type: MemoryType | None,
        project: str | None,
        q: str | None,
        limit: int,
        include_past: bool = False,
    ) -> list[Memory]:
        query = select(Memory).where(Memory.user_id == user_id)
        if not include_past:
            query = query.where(Memory.valid_to.is_(None))
        if agent_id is not None:
            query = query.where(Memory.agent_id == agent_id)
        if shared is True:
            query = query.where(Memory.agent_id.is_(None))
        elif shared is False:
            query = query.where(Memory.agent_id.is_not(None))
        if memory_type is not None:
            query = query.where(Memory.memory_type == memory_type.value)
        if project:
            query = query.where(Memory.project == project)
        if q:
            pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            query = query.where(or_(Memory.title.ilike(pattern), Memory.content.ilike(pattern)))
        query = query.order_by(
            Memory.valid_to.is_not(None), Memory.pinned.desc(), Memory.updated_at.desc()
        ).limit(limit)
        return list((await self.db.execute(query)).scalars())

    def _check_content(self, content: str) -> str:
        content = content.strip()
        if not content:
            raise InvalidMemory("The memory text is empty.")
        limit = self.settings.memory_entry_max_chars
        if len(content) > limit:
            raise InvalidMemory(
                f"The memory text is too long (at most {limit} characters).",
                code="memory_too_long",
                details={"max_chars": limit, "chars": len(content)},
            )
        return content

    async def _check_scope(
        self,
        user_id: uuid.UUID,
        memory_type: MemoryType,
        agent_id: uuid.UUID | None,
        project: str | None,
    ) -> None:
        if memory_type == MemoryType.USER and agent_id is not None:
            raise InvalidMemory(
                "Memories about you are shared by all agents: leave the agent empty."
            )
        if memory_type in AGENT_SCOPED and agent_id is None:
            raise InvalidMemory("Choose the agent this memory belongs to.")
        if memory_type == MemoryType.PROJECT and not project:
            raise InvalidMemory("Give the project a name.")
        if agent_id is not None:
            agent = await self._agent(user_id, agent_id)
            if agent.agent_type == AgentType.SUBAGENT.value:
                raise InvalidMemory("Subagents are temporary and have no memory of their own.")

    def _revision(self, memory: Memory, changed_by: str) -> MemoryRevision:
        return MemoryRevision(
            memory_id=memory.id,
            user_id=memory.user_id,
            revision=memory.revision,
            memory_type=memory.memory_type,
            agent_id=memory.agent_id,
            project=memory.project,
            title=memory.title,
            content=memory.content,
            pinned=memory.pinned,
            changed_by=changed_by,
        )

    async def _audit(
        self,
        action: str,
        user_id: uuid.UUID,
        memory: Memory,
        *,
        actor: Literal["user", "system", "agent"] = "user",
        **details: object,
    ) -> None:
        """The audit row and the event (other devices refresh memory), in the caller's
        transaction. Never the content: memory can hold personal details."""
        await bus.emit(
            self.db,
            user_id=user_id,
            type="memory.changed",
            payload={"memory_id": str(memory.id), "action": action},
        )
        await self.audit.record(
            action,
            "success",
            actor_type=actor,
            actor_id=user_id if actor == "user" else None,
            user_id=user_id,
            resource_type="memory",
            resource_id=str(memory.id),
            details={
                "type": memory.memory_type,
                "agent_id": str(memory.agent_id) if memory.agent_id else None,
                **details,
            },
        )

    async def create(self, user_id: uuid.UUID, data: MemoryCreate) -> Memory:
        project = data.project.strip() if data.project else None
        await self._check_scope(user_id, data.memory_type, data.agent_id, project)
        memory = Memory(
            user_id=user_id,
            agent_id=data.agent_id,
            memory_type=data.memory_type.value,
            project=project,
            title=data.title.strip() or data.title,
            content=self._check_content(data.content),
            pinned=data.pinned,
            revision=1,
            created_by="user",
        )
        self.db.add(memory)
        await self.db.flush()
        self.db.add(self._revision(memory, "user"))
        await self._audit("memory.created", user_id, memory)
        await bus.commit(self.db)
        return memory

    async def save_from_ide(
        self, user_id: uuid.UUID, *, title: str, content: str, project: str | None
    ) -> Memory:
        """A fact or project note the IDE model saved over the MCP bridge. The IDE reads
        untrusted repositories, so this is consent-gated like the chat's own writes: learning
        must be on, the row says it came from the IDE (``created_by="ide"``), the audit
        journal records it, and the owner can undo it in Settings → Memory."""
        await self.require_learning(user_id)
        project = project.strip() if project else None
        memory = Memory(
            user_id=user_id,
            agent_id=None,
            memory_type=MemoryType.PROJECT.value if project else MemoryType.USER.value,
            project=project,
            title=title.strip()[:200] or "IDE",
            content=self._check_content(content),
            revision=1,
            created_by="ide",
        )
        self.db.add(memory)
        await self.db.flush()
        self.db.add(self._revision(memory, "ide"))
        await self._audit("memory.created", user_id, memory, actor="agent", source="ide")
        await bus.commit(self.db)
        return memory

    async def require_learning(self, user_id: uuid.UUID) -> None:
        if not await learning_enabled(self.db, user_id, self.settings):
            raise LearningOff()

    async def keep_note(
        self, user_id: uuid.UUID, *, project: str, title: str, content: str | None
    ) -> Memory | None:
        """A shared ``project`` note moloko keeps up to date itself (the chess teacher's weak
        spots, #127): one current note per project and title, ``created_by="system"``. New text
        is a new revision; ``None`` closes the note (``valid_to``). The owner edits or deletes
        it like any memory. In the caller's transaction (not committed)."""
        memory = (
            await self.db.execute(
                select(Memory)
                .where(
                    Memory.user_id == user_id,
                    Memory.agent_id.is_(None),
                    Memory.memory_type == MemoryType.PROJECT.value,
                    Memory.project == project,
                    Memory.title == title,
                    Memory.created_by == "system",
                    Memory.valid_to.is_(None),
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if content is None:
            if memory is not None:
                memory.valid_to = datetime.now(UTC)
                memory.updated_at = datetime.now(UTC)
                await self._audit("memory.closed", user_id, memory, actor="system")
            return None
        content = self._check_content(content[: self.settings.memory_entry_max_chars])
        if memory is None:
            memory = Memory(
                user_id=user_id,
                agent_id=None,
                memory_type=MemoryType.PROJECT.value,
                project=project,
                title=title,
                content=content,
                revision=1,
                created_by="system",
            )
            self.db.add(memory)
            await self.db.flush()
            self.db.add(self._revision(memory, "system"))
            await self._audit("memory.created", user_id, memory, actor="system")
        elif memory.content != content:
            memory.content = content
            memory.revision += 1
            memory.updated_at = datetime.now(UTC)
            self.db.add(self._revision(memory, "system"))
            await self._audit(
                "memory.updated", user_id, memory, actor="system", changed=["content"]
            )
        return memory

    async def update(self, user_id: uuid.UUID, memory_id: uuid.UUID, data: MemoryUpdate) -> Memory:
        memory = (
            await self.db.execute(select(Memory).where(Memory.id == memory_id).with_for_update())
        ).scalar_one_or_none()
        if memory is None or memory.user_id != user_id:
            raise NotFound("Memory not found.")
        changed: list[str] = []
        if data.title is not None and data.title.strip() != memory.title:
            memory.title = data.title.strip()
            changed.append("title")
        if data.content is not None:
            content = self._check_content(data.content)
            if content != memory.content:
                memory.content = content
                changed.append("content")
        if "project" in data.model_fields_set:
            project = data.project.strip() if data.project else None
            if project != memory.project:
                await self._check_scope(
                    user_id, MemoryType(memory.memory_type), memory.agent_id, project
                )
                memory.project = project
                changed.append("project")
        if data.pinned is not None and data.pinned != memory.pinned:
            memory.pinned = data.pinned
            changed.append("pinned")
        if data.mention is not None and data.mention != memory.mention:
            memory.mention = data.mention
            changed.append("mention")
        if changed:
            memory.revision += 1
            memory.updated_at = datetime.now(UTC)
            self.db.add(self._revision(memory, "user"))
            await self._audit("memory.updated", user_id, memory, changed=changed)
        await bus.commit(self.db)
        return memory

    async def delete(self, user_id: uuid.UUID, memory_id: uuid.UUID) -> None:
        """Deleting removes the entry and its history (the owner asked to forget it)."""
        memory = await self.get(user_id, memory_id)
        await self._audit("memory.deleted", user_id, memory)
        await self.db.delete(memory)
        await bus.commit(self.db)

    async def undo_learned(self, user_id: uuid.UUID, memory_id: uuid.UUID) -> Memory | None:
        """Undo what moloko learned, merged at night, or the chat wrote: that fact is deleted,
        and the facts it replaced (one for an update, several for a nightly merge) are current
        again. Returns the restored fact. Closing a fact is undone on the closed fact itself."""
        restored = await self._undo(user_id, await self._locked(user_id, memory_id))
        await bus.commit(self.db)
        return restored

    async def _locked(self, user_id: uuid.UUID, memory_id: uuid.UUID) -> Memory:
        memory = (
            await self.db.execute(select(Memory).where(Memory.id == memory_id).with_for_update())
        ).scalar_one_or_none()
        if memory is None or memory.user_id != user_id:
            raise NotFound("Memory not found.")
        return memory

    async def _undo(self, user_id: uuid.UUID, memory: Memory) -> Memory | None:
        restored: Memory | None = None
        memory_id = memory.id
        await mark_undone(self.db, user_id, memory_id)  # the chat's op, if it made this
        if memory.created_by in UNDOABLE_SOURCES and memory.valid_to is None:
            replaced = list(
                (
                    await self.db.execute(
                        select(Memory)
                        .where(Memory.superseded_by == memory.id, Memory.user_id == user_id)
                        .order_by(Memory.valid_from)
                        .with_for_update()
                    )
                ).scalars()
            )
            for old in replaced:
                old.valid_to = None
                old.superseded_by = None
                old.updated_at = datetime.now(UTC)
            restored = replaced[-1] if replaced else None
            await self._audit("memory.learn_undone", user_id, memory)
            await self.db.delete(memory)
        elif memory.valid_to is not None and memory.superseded_by is None:
            memory.valid_to = None  # a fact moloko closed: current again
            memory.updated_at = datetime.now(UTC)
            restored = memory
            await self._audit("memory.learn_undone", user_id, memory)
        else:
            raise InvalidMemory("Only what moloko learned or closed can be undone.")
        return restored

    async def undo_answer(self, user_id: uuid.UUID, message_id: uuid.UUID) -> int:
        """«Отменить» under an answer: every memory change the chat made in it that is not
        undone yet, newest first (a fact remembered and then corrected comes apart in order),
        in one transaction — all or none. Returns how many were undone."""
        message = await self.db.get(Message, message_id)
        if message is None or message.user_id != user_id or message.role != "assistant":
            raise NotFound("Message not found.")
        ops = (message.memory_used or {}).get("ops") or []
        pending = [o for o in ops if o.get("undo") and not o.get("undone")]
        gone: set[str] = set()
        for op in reversed(pending):
            memory = (
                await self.db.execute(
                    select(Memory).where(Memory.id == uuid.UUID(op["undo"])).with_for_update()
                )
            ).scalar_one_or_none()
            if memory is None or memory.user_id != user_id:
                gone.add(op["id"])  # deleted in Settings meanwhile: nothing left to undo
                continue
            await self._undo(user_id, memory)
        # ``message`` is the row mark_undone already rewrote (one session, one object).
        if gone and message.memory_used:
            message.memory_used = {
                **message.memory_used,
                "ops": [
                    {**o, "undone": True} if o.get("id") in gone else o
                    for o in message.memory_used.get("ops", [])
                ],
            }
        if pending:
            await self.audit.record(
                "memory.answer_undone",
                "success",
                actor_type="user",
                actor_id=user_id,
                user_id=user_id,
                resource_type="message",
                resource_id=str(message_id),
                details={"ops": len(pending)},
            )
        await bus.commit(self.db)
        return len(pending)

    async def mark_wrong(
        self, user_id: uuid.UUID, memory_id: uuid.UUID, content: str | None
    ) -> Memory:
        """ "wrong": the owner says a fact is wrong. It is closed (kept as history), and the
        owner's own text, when given, replaces it as a new fact (``created_by="user"``). The
        text may come in a second call on the closed fact. Returns the replacement, or the
        closed fact. An owner action, so any of the owner's facts may be marked."""
        memory = await self._locked(user_id, memory_id)
        if memory.superseded_by is not None:
            raise InvalidMemory(
                "This fact was already replaced; edit the new one in Settings → Memory.",
                code="memory_already_replaced",
            )
        text = self._check_content(content) if content is not None else None
        now = datetime.now(UTC)
        if memory.valid_to is None:
            memory.valid_to = now
            memory.updated_at = now
        new: Memory | None = None
        if text is not None:
            new = Memory(
                user_id=user_id,
                agent_id=memory.agent_id,
                memory_type=memory.memory_type,
                project=memory.project,
                title=memory.title,
                content=text,
                pinned=memory.pinned,
                mention=memory.mention,
                revision=1,
                created_by="user",
                valid_from=now,
            )
            self.db.add(new)
            await self.db.flush()
            self.db.add(self._revision(new, "user"))
            memory.superseded_by = new.id
        await self._audit("memory.marked_wrong", user_id, memory, replaced=new is not None)
        await bus.commit(self.db)
        return new if new is not None else memory

    async def revisions(self, user_id: uuid.UUID, memory_id: uuid.UUID) -> list[MemoryRevision]:
        await self.get(user_id, memory_id)
        rows = await self.db.execute(
            select(MemoryRevision)
            .where(MemoryRevision.memory_id == memory_id)
            .order_by(MemoryRevision.revision.desc())
        )
        return list(rows.scalars())

    async def context_for(self, user_id: uuid.UUID, agent_id: uuid.UUID) -> MemoryContext:
        agent = await self._agent(user_id, agent_id)
        return await build_memory_context(self.db, agent, self.settings)
