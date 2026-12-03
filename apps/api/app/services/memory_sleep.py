"""The tidy-up's journal (``memory/sleep.py``): what each night changed, with undo per item,
the owner's answer to proposed merges of pinned facts, and the observations it proposed."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import Conflict, NotFound
from app.events import bus
from app.memory.learn import learning_enabled
from app.memory.sleep_steps import merge_facts
from app.models.episode import Episode
from app.models.help import HelpPreference
from app.models.memory import Memory
from app.models.profile import ProfileBlock, ProfileBlockRevision
from app.models.sleep import MemorySleepRun, Observation
from app.schemas.memory_sleep import (
    ObservationOut,
    SleepFactRef,
    SleepItemOut,
    SleepJournalOut,
    SleepPreferenceRef,
    SleepRef,
    SleepRunOut,
)
from app.services.audit import AuditService

UNDOABLE = ("merge", "merge_proposed", "close", "episode", "profile")
SHOWN = ("merge", "merge_proposed", "close", "episode", "observation", "help", "profile")


class ItemChanged(Conflict):
    code = "sleep_item_changed"
    message = "This changed after the tidy-up, so it cannot be undone here. Edit it in Memory."


def observation_out(o: Observation) -> ObservationOut:
    ids = (o.evidence or {}).get("episodes") or []
    return ObservationOut(
        id=o.id,
        text=o.text,
        kind=o.kind,
        status=o.status,
        run_id=o.run_id,
        episode_ids=[uuid.UUID(i) for i in ids],
        created_at=o.created_at,
        decided_at=o.decided_at,
    )


def _ids(values: list[Any]) -> list[uuid.UUID]:
    return [uuid.UUID(str(v)) for v in values if v]


class SleepService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.audit = AuditService(db)

    async def _record(self, user_id: uuid.UUID, action: str, resource: str, **details: Any) -> None:
        await self.audit.record(
            action,
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="memory_sleep",
            resource_id=resource,
            details=details,
        )

    # --- the journal -------------------------------------------------------------------------

    async def journal(self, user_id: uuid.UUID, limit: int) -> SleepJournalOut:
        runs = list(
            (
                await self.db.execute(
                    select(MemorySleepRun)
                    .where(MemorySleepRun.user_id == user_id)
                    .order_by(MemorySleepRun.started_at.desc())
                    .limit(limit)
                )
            ).scalars()
        )
        enabled = self.settings.memory_sleep_enabled and await learning_enabled(
            self.db, user_id, self.settings
        )
        return SleepJournalOut(enabled=enabled, runs=await self._runs_out(user_id, runs))

    async def _runs_out(self, user_id: uuid.UUID, runs: list[MemorySleepRun]) -> list[SleepRunOut]:
        items = [it for r in runs for it in r.items or [] if it.get("kind") in SHOWN]
        refs = [[*(it.get("facts") or []), it.get("memory_id")] for it in items]
        fact_ids = {i for r in refs for i in _ids(r)}
        facts = {
            m.id: m
            for m in (
                await self.db.execute(
                    select(Memory).where(Memory.id.in_(fact_ids), Memory.user_id == user_id)
                )
            ).scalars()
        }
        episodes = {
            e.id: e
            for e in (
                await self.db.execute(
                    select(Episode).where(
                        Episode.id.in_(_ids([it.get("episode_id") for it in items])),
                        Episode.user_id == user_id,
                    )
                )
            ).scalars()
        }
        observations = {
            o.id: o
            for o in (
                await self.db.execute(
                    select(Observation).where(
                        Observation.id.in_(_ids([it.get("observation_id") for it in items])),
                        Observation.user_id == user_id,
                    )
                )
            ).scalars()
        }
        prefs = {
            p.id: p
            for p in (
                await self.db.execute(
                    select(HelpPreference).where(
                        HelpPreference.id.in_(_ids([it.get("preference_id") for it in items])),
                        HelpPreference.user_id == user_id,
                    )
                )
            ).scalars()
        }

        def fact_ref(i: uuid.UUID) -> SleepFactRef:
            m = facts.get(i)
            return SleepFactRef(
                id=i, title=m.title if m else None, current=bool(m and m.valid_to is None)
            )

        def item_out(it: dict[str, Any]) -> SleepItemOut | None:
            kind, status = it["kind"], it["status"]
            out = SleepItemOut(id=it["id"], kind=kind, status=status)
            out.facts = [fact_ref(i) for i in _ids(it.get("facts") or [])]
            if it.get("memory_id"):
                mid = uuid.UUID(it["memory_id"])
                m = facts.get(mid)
                # An undone merge deleted moloko's fact: its title stays in the item.
                out.memory = SleepRef(id=mid, title=m.title if m else it.get("title"))
            if it.get("episode_id"):
                eid = uuid.UUID(it["episode_id"])
                e = episodes.get(eid)
                out.episode = SleepRef(id=eid, title=e.title if e else None)
            if kind == "observation":
                o = observations.get(uuid.UUID(it["observation_id"]))
                if o is None:
                    return None
                out.observation = observation_out(o)
                out.status = o.status
            if kind == "help":
                p = prefs.get(uuid.UUID(it["preference_id"]))
                if p is None:
                    return None
                out.preference = SleepPreferenceRef(id=p.id, text=p.text, status=p.status)
                out.status = p.status
            if kind == "profile":
                out.blocks = list((it.get("blocks") or {}).keys())
            if kind == "merge_proposed":
                out.title, out.content = it.get("title"), it.get("content")
                if status == "accepted" and out.memory and out.memory.title is None:
                    out.memory.title = it.get("title")
            done = status == "done" or (kind == "merge_proposed" and status == "accepted")
            out.can_undo = done and kind in UNDOABLE
            return out

        result = []
        for r in runs:
            shown = [item_out(it) for it in r.items or [] if it.get("kind") in SHOWN]
            result.append(
                SleepRunOut(
                    id=r.id,
                    started_at=r.started_at,
                    finished_at=r.finished_at,
                    calls=r.calls,
                    cost_usd=r.cost_usd,
                    merged=r.merged,
                    closed=r.closed,
                    proposed=r.proposed,
                    stopped=r.stopped,
                    error=r.error,
                    items=[x for x in shown if x is not None],
                )
            )
        return result

    async def _item(
        self, user_id: uuid.UUID, run_id: uuid.UUID, item_id: str
    ) -> tuple[MemorySleepRun, dict[str, Any]]:
        run = (
            await self.db.execute(
                select(MemorySleepRun).where(MemorySleepRun.id == run_id).with_for_update()
            )
        ).scalar_one_or_none()
        if run is None or run.user_id != user_id:
            raise NotFound("Tidy-up not found.")
        for it in run.items or []:
            if it.get("id") == item_id and it.get("kind") in SHOWN:
                return run, it
        raise NotFound("This item is not in the tidy-up.")

    async def _set_status(self, run: MemorySleepRun, item_id: str, **changes: Any) -> None:
        run.items = [({**it, **changes} if it.get("id") == item_id else it) for it in run.items]

    async def _one(self, user_id: uuid.UUID, run: MemorySleepRun) -> SleepRunOut:
        return (await self._runs_out(user_id, [run]))[0]

    async def undo(self, user_id: uuid.UUID, run_id: uuid.UUID, item_id: str) -> SleepRunOut:
        """Put back what one item changed: merged facts come back (the merged one goes), a
        closed fact is current again (an episode made from it is withdrawn), profile blocks
        get their text from before. Refused when the thing changed since."""
        run, it = await self._item(user_id, run_id, item_id)
        kind, status = it["kind"], it["status"]
        accepted_merge = kind == "merge_proposed" and status == "accepted"
        if status != "done" and not accepted_merge:
            raise Conflict("This item cannot be undone.")
        now = datetime.now(UTC)
        if kind in ("merge", "merge_proposed"):
            merged = await self.db.get(Memory, uuid.UUID(it["memory_id"]), with_for_update=True)
            if merged is None or merged.user_id != user_id or merged.valid_to is not None:
                raise ItemChanged()
            for fact in await self._closed_by(user_id, _ids(it["facts"]), merged.id):
                fact.valid_to = None
                fact.superseded_by = None
                fact.updated_at = now
            # moloko's own merged fact goes, like an undone learned fact; the owner's facts
            # are back exactly as they were.
            await self.db.delete(merged)
        elif kind in ("close", "episode"):
            closed = await self.db.get(Memory, _ids(it["facts"])[0], with_for_update=True)
            if closed is None or closed.user_id != user_id or closed.valid_to is None:
                raise ItemChanged()
            if closed.superseded_by is not None:
                raise ItemChanged()
            closed.valid_to = None
            closed.updated_at = now
            if kind == "episode":
                episode = await self.db.get(Episode, uuid.UUID(it["episode_id"]))
                if episode is not None and episode.valid_to is None:
                    episode.valid_to = now
        elif kind == "profile":
            await self._restore_blocks(user_id, it.get("blocks") or {})
        else:
            raise Conflict("This item cannot be undone.")
        await self._set_status(run, item_id, status="undone")
        await self._record(user_id, "memory.sleep_undone", str(run.id), kind=kind)
        await bus.commit(self.db)
        return await self._one(user_id, run)

    async def _closed_by(
        self, user_id: uuid.UUID, fact_ids: list[uuid.UUID], merged_id: uuid.UUID
    ) -> list[Memory]:
        """The merged facts, still closed by this merge (else the item changed since)."""
        rows = list(
            (
                await self.db.execute(
                    select(Memory)
                    .where(Memory.id.in_(fact_ids), Memory.user_id == user_id)
                    .with_for_update()
                )
            ).scalars()
        )
        if not rows or any(m.superseded_by != merged_id for m in rows):
            raise ItemChanged()
        return rows

    async def _restore_blocks(self, user_id: uuid.UUID, before: dict[str, int]) -> None:
        """Each block back to its revision from before the tidy-up, unless someone wrote it
        after the tidy-up (then that block is left alone)."""
        from app.memory.profile import ensure_blocks, write_block

        blocks = await ensure_blocks(self.db, user_id, for_update=True)
        restored = 0
        for key, revision in before.items():
            block = blocks.get(key)
            if block is None or block.revision != revision + 1 or block.updated_by != "moloko":
                continue
            content = await self._revision_text(block, revision)
            if content is not None and write_block(
                self.db, block, content, by="user", settings=self.settings, respect_lock=False
            ):
                restored += 1
        if not restored:
            raise ItemChanged()
        await self.db.flush()

    async def _revision_text(self, block: ProfileBlock, revision: int) -> str | None:
        if revision == 0:
            return ""
        return (
            await self.db.execute(
                select(ProfileBlockRevision.content).where(
                    ProfileBlockRevision.block_id == block.id,
                    ProfileBlockRevision.revision == revision,
                )
            )
        ).scalar_one_or_none()

    async def decide_merge(
        self, user_id: uuid.UUID, run_id: uuid.UUID, item_id: str, accept: bool
    ) -> SleepRunOut:
        """The owner's answer to a proposed merge of pinned facts. Accepted: merged now (the
        new fact stays pinned); rejected: never proposed again."""
        run, it = await self._item(user_id, run_id, item_id)
        if it["kind"] != "merge_proposed" or it["status"] != "proposed":
            raise Conflict("This merge is not waiting for your answer.")
        if not accept:
            await self._set_status(run, item_id, status="rejected")
        else:
            new = await merge_facts(
                self.db,
                user_id,
                _ids(it["facts"]),
                str(it.get("title") or ""),
                str(it.get("content") or ""),
                self.settings,
                datetime.now(UTC),
                allow_pinned=True,
            )
            if new is None:
                raise ItemChanged()
            await self._set_status(run, item_id, status="accepted", memory_id=str(new.id))
        await self._record(
            user_id, "memory.sleep_merge_" + ("accepted" if accept else "rejected"), str(run.id)
        )
        await bus.commit(self.db)
        return await self._one(user_id, run)

    # --- observations ------------------------------------------------------------------------

    async def observations(self, user_id: uuid.UUID, status: str | None) -> list[ObservationOut]:
        query = select(Observation).where(Observation.user_id == user_id)
        if status:
            query = query.where(Observation.status == status)
        rows = await self.db.execute(query.order_by(Observation.created_at.desc()).limit(200))
        return [observation_out(o) for o in rows.scalars()]

    async def decide_observation(
        self, user_id: uuid.UUID, observation_id: uuid.UUID, accept: bool
    ) -> ObservationOut:
        """Accepted: chat prompts see it (as data) from now on. Rejected: never shown and
        never proposed again. Either can be changed back later."""
        o = await self.db.get(Observation, observation_id, with_for_update=True)
        if o is None or o.user_id != user_id:
            raise NotFound("Observation not found.")
        status = "accepted" if accept else "rejected"
        if o.status != status:
            o.status = status
            o.decided_at = datetime.now(UTC)
            await self._record(user_id, "memory.observation_" + status, str(o.id), kind=o.kind)
        await bus.commit(self.db)
        return observation_out(o)
