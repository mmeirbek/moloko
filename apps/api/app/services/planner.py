"""The owner's day planner (#126): blocks on a timeline, routines, habits, day notes.

Everything is on the owner's wall clock (``memory.prompt.owner_now``): a local date plus
minutes from midnight. Routines are copied into ``day_blocks`` lazily, the first time a day
is read (``INSERT … ON CONFLICT DO NOTHING`` on ``(routine_id, day)``); from then on the copy
is an ordinary block. A deleted copy becomes ``skipped`` instead, or the next read would bring
it back. One service for the web page, the chat tools (``planner/chat_tools.py``) and the
morning / evening messages (``outreach/rituals.py``).
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound
from app.memory.prompt import owner_now
from app.models.planner import DayBlock, DayNote, DayRoutine, Habit, HabitCheck
from app.models.schedule import Schedule
from app.schedules.recurrence import next_after
from app.schemas.planner import (
    AgentRunOut,
    BlockCreate,
    BlockOut,
    BlockUpdate,
    DayOut,
    DaysOut,
    HabitCreate,
    HabitDay,
    HabitOut,
    HabitUpdate,
    NoteIn,
    NoteOut,
    RoutineCreate,
    RoutineOut,
    RoutineUpdate,
)
from app.services.schedules import stored_rule

logger = logging.getLogger("moloko.planner")

MAX_DAYS = 14
MAX_BLOCKS_PER_DAY = 60
MAX_HABITS = 20
MAX_ROUTINES = 40
STREAK_WINDOW = 400  # days of checks read for a streak
DAY_END = 24 * 60


class PlannerLimit(AppError):
    status_code = 409
    code = "planner_limit"
    message = "Too many items in the planner."


class BlockTooLong(AppError):
    status_code = 422
    code = "block_past_midnight"
    message = "A block ends by midnight; split it into two days."


def _check_end(start_min: int, duration_min: int) -> None:
    if start_min + duration_min > DAY_END:
        raise BlockTooLong()


def habit_out(h: Habit) -> HabitOut:
    return HabitOut(
        id=h.id,
        title=h.title,
        icon=h.icon,
        target=h.target,
        position=h.position,
        archived=h.archived_at is not None,
    )


def streak(met: set[date], day: date) -> int:
    """Days in a row with the target met, ending ``day`` — or the day before while ``day`` is
    not met yet (today's streak does not break before the day is over)."""
    cursor = day if day in met else day - timedelta(days=1)
    n = 0
    while cursor in met:
        n += 1
        cursor -= timedelta(days=1)
    return n


class PlannerService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def now(self, user_id: uuid.UUID) -> datetime:
        return await owner_now(self.db, user_id)

    # --- reading -----------------------------------------------------------------------

    async def days(self, user_id: uuid.UUID, start: date | None, count: int) -> DaysOut:
        now = await self.now(user_id)
        first = start or now.date()
        count = max(1, min(count, MAX_DAYS))
        span = [first + timedelta(days=i) for i in range(count)]
        await self._copy_routines(user_id, span)
        blocks = list(
            (
                await self.db.execute(
                    select(DayBlock)
                    .where(DayBlock.user_id == user_id, DayBlock.day.between(span[0], span[-1]))
                    .order_by(DayBlock.day, DayBlock.start_min, DayBlock.created_at)
                )
            ).scalars()
        )
        notes = {
            n.day: n
            for n in (
                await self.db.execute(
                    select(DayNote).where(
                        DayNote.user_id == user_id, DayNote.day.between(span[0], span[-1])
                    )
                )
            ).scalars()
        }
        habits = await self.habits(user_id)
        checks = await self._checks([h.id for h in habits], span[0], span[-1])
        schedules = list(
            (
                await self.db.execute(
                    select(Schedule).where(Schedule.user_id == user_id, Schedule.enabled.is_(True))
                )
            ).scalars()
        )
        out: list[DayOut] = []
        for day in span:
            note = notes.get(day)
            out.append(
                DayOut(
                    day=day,
                    blocks=[BlockOut.model_validate(b) for b in blocks if b.day == day],
                    agent_runs=agent_runs(schedules, day, now),
                    habits=[
                        HabitDay(
                            habit_id=h.id,
                            count=checks.get(h.id, {}).get(day, 0),
                            streak=streak(
                                {d for d, c in checks.get(h.id, {}).items() if c >= h.target}, day
                            ),
                        )
                        for h in habits
                    ],
                    note=NoteOut(
                        plan=note.plan, review=note.review, energy=note.energy, mood=note.mood
                    )
                    if note
                    else NoteOut(),
                )
            )
        await self.db.commit()  # the routine copies
        return DaysOut(
            today=now.date(),
            now_min=now.hour * 60 + now.minute,
            timezone=str(now.tzinfo),
            habits=[habit_out(h) for h in habits],
            days=out,
        )

    async def _copy_routines(self, user_id: uuid.UUID, span: list[date]) -> None:
        routines = list(
            (
                await self.db.execute(
                    select(DayRoutine).where(
                        DayRoutine.user_id == user_id, DayRoutine.active.is_(True)
                    )
                )
            ).scalars()
        )
        stamp = datetime.now(UTC)  # the same in both: "untouched" (_drop_future_copies)
        rows = [
            {
                "id": uuid.uuid4(),
                "created_at": stamp,
                "updated_at": stamp,
                "user_id": user_id,
                "day": day,
                "start_min": r.start_min,
                "duration_min": r.duration_min,
                "title": r.title,
                "category": r.category,
                "routine_id": r.id,
            }
            for r in routines
            for day in span
            if day >= r.starts_on and day.isoweekday() in (r.weekdays or [])
        ]
        if rows:
            await self.db.execute(
                insert(DayBlock)
                .values(rows)
                .on_conflict_do_nothing(constraint="uq_day_blocks_routine_day")
            )

    async def _checks(
        self, habit_ids: list[uuid.UUID], first: date, last: date
    ) -> dict[uuid.UUID, dict[date, int]]:
        if not habit_ids:
            return {}
        rows = await self.db.execute(
            select(HabitCheck).where(
                HabitCheck.habit_id.in_(habit_ids),
                HabitCheck.day.between(first - timedelta(days=STREAK_WINDOW), last),
            )
        )
        out: dict[uuid.UUID, dict[date, int]] = {}
        for c in rows.scalars():
            out.setdefault(c.habit_id, {})[c.day] = c.count
        return out

    # --- blocks ------------------------------------------------------------------------

    async def _block(self, user_id: uuid.UUID, block_id: uuid.UUID) -> DayBlock:
        block = await self.db.get(DayBlock, block_id)
        if block is None or block.user_id != user_id:
            raise NotFound("Block not found.")
        return block

    async def create_block(
        self, user_id: uuid.UUID, body: BlockCreate, *, source: str = "owner"
    ) -> DayBlock:
        _check_end(body.start_min, body.duration_min)
        n = await self.db.scalar(
            select(func.count())
            .select_from(DayBlock)
            .where(DayBlock.user_id == user_id, DayBlock.day == body.day)
        )
        if (n or 0) >= MAX_BLOCKS_PER_DAY:
            raise PlannerLimit(details={"max": MAX_BLOCKS_PER_DAY})
        routine_id = None
        if body.repeat_weekdays:
            routine = await self.create_routine(
                user_id,
                RoutineCreate(
                    title=body.title,
                    category=body.category,
                    start_min=body.start_min,
                    duration_min=body.duration_min,
                    weekdays=body.repeat_weekdays,
                ),
                starts_on=body.day,
                commit=False,
            )
            if body.day.isoweekday() in routine.weekdays:
                routine_id = routine.id
        block = DayBlock(
            user_id=user_id,
            day=body.day,
            start_min=body.start_min,
            duration_min=body.duration_min,
            title=body.title.strip(),
            category=body.category,
            note=body.note,
            status="planned",
            source=source,
            routine_id=routine_id,
        )
        self.db.add(block)
        await self.db.commit()
        return block

    async def update_block(
        self, user_id: uuid.UUID, block_id: uuid.UUID, body: BlockUpdate
    ) -> DayBlock:
        block = await self._block(user_id, block_id)
        old_day = block.day
        fields = body.model_dump(exclude_unset=True)
        for key in ("title", "category", "note", "start_min", "duration_min", "day"):
            if fields.get(key) is not None:
                setattr(block, key, fields[key].strip() if key == "title" else fields[key])
        if fields.get("status") is not None and fields["status"] != block.status:
            block.status = fields["status"]
            block.done_at = datetime.now(UTC) if block.status == "done" else None
        _check_end(block.start_min, block.duration_min)
        if block.routine_id is not None and block.day != old_day:
            # A routine's copy moved to another day becomes a one-off there; its old day
            # keeps a skipped copy, or the next read would copy the routine there again.
            routine_id, block.routine_id = block.routine_id, None
            await self.db.flush()
            self.db.add(
                DayBlock(
                    user_id=user_id,
                    day=old_day,
                    start_min=block.start_min,
                    duration_min=block.duration_min,
                    title=block.title,
                    category=block.category,
                    status="skipped",
                    source=block.source,
                    routine_id=routine_id,
                )
            )
        await self.db.commit()
        return block

    async def delete_block(self, user_id: uuid.UUID, block_id: uuid.UUID) -> DayBlock | None:
        """A routine's copy is skipped (returned), any other block is deleted (None)."""
        block = await self._block(user_id, block_id)
        if block.routine_id is not None:
            block.status = "skipped"
            block.done_at = None
            await self.db.commit()
            return block
        await self.db.delete(block)
        await self.db.commit()
        return None

    # --- routines ----------------------------------------------------------------------

    async def routines(self, user_id: uuid.UUID) -> list[RoutineOut]:
        rows = await self.db.execute(
            select(DayRoutine)
            .where(DayRoutine.user_id == user_id)
            .order_by(DayRoutine.start_min, DayRoutine.created_at)
        )
        return [RoutineOut.model_validate(r) for r in rows.scalars()]

    async def create_routine(
        self,
        user_id: uuid.UUID,
        body: RoutineCreate,
        *,
        starts_on: date | None = None,
        commit: bool = True,
    ) -> DayRoutine:
        _check_end(body.start_min, body.duration_min)
        count = len(await self.routines(user_id))
        if count >= MAX_ROUTINES:
            raise PlannerLimit(details={"max": MAX_ROUTINES})
        routine = DayRoutine(
            user_id=user_id,
            title=body.title.strip(),
            category=body.category,
            start_min=body.start_min,
            duration_min=body.duration_min,
            weekdays=sorted(set(body.weekdays)),
            active=True,
            starts_on=starts_on or (await self.now(user_id)).date(),
        )
        self.db.add(routine)
        await self.db.flush()
        if commit:
            await self.db.commit()
        return routine

    async def _routine(self, user_id: uuid.UUID, routine_id: uuid.UUID) -> DayRoutine:
        routine = await self.db.get(DayRoutine, routine_id)
        if routine is None or routine.user_id != user_id:
            raise NotFound("Routine not found.")
        return routine

    async def update_routine(
        self, user_id: uuid.UUID, routine_id: uuid.UUID, body: RoutineUpdate
    ) -> DayRoutine:
        routine = await self._routine(user_id, routine_id)
        fields: dict[str, Any] = body.model_dump(exclude_unset=True)
        for key, value in fields.items():
            if value is not None:
                setattr(routine, key, sorted(set(value)) if key == "weekdays" else value)
        _check_end(routine.start_min, routine.duration_min)
        await self._drop_future_copies(user_id, routine.id)
        await self.db.commit()
        return routine

    async def delete_routine(self, user_id: uuid.UUID, routine_id: uuid.UUID) -> None:
        """Future planned copies go with it; the past and anything touched stays."""
        routine = await self._routine(user_id, routine_id)
        await self._drop_future_copies(user_id, routine.id)
        await self.db.delete(routine)
        await self.db.commit()

    async def _drop_future_copies(self, user_id: uuid.UUID, routine_id: uuid.UUID) -> None:
        """Untouched copies from today on are recopied from the routine on the next read.
        A copy is inserted with equal stamps (``_copy_routines``); any change moves
        ``updated_at``."""
        today = (await self.now(user_id)).date()
        await self.db.execute(
            delete(DayBlock).where(
                DayBlock.routine_id == routine_id,
                DayBlock.day >= today,
                DayBlock.status == "planned",
                DayBlock.updated_at == DayBlock.created_at,
            )
        )

    # --- habits ------------------------------------------------------------------------

    async def habits(self, user_id: uuid.UUID, *, archived: bool = False) -> list[Habit]:
        query = select(Habit).where(Habit.user_id == user_id)
        if not archived:
            query = query.where(Habit.archived_at.is_(None))
        rows = await self.db.execute(query.order_by(Habit.position, Habit.created_at))
        return list(rows.scalars())

    async def _habit(self, user_id: uuid.UUID, habit_id: uuid.UUID) -> Habit:
        habit = await self.db.get(Habit, habit_id)
        if habit is None or habit.user_id != user_id:
            raise NotFound("Habit not found.")
        return habit

    async def create_habit(self, user_id: uuid.UUID, body: HabitCreate) -> Habit:
        existing = await self.habits(user_id, archived=True)
        if len(existing) >= MAX_HABITS:
            raise PlannerLimit(details={"max": MAX_HABITS})
        habit = Habit(
            user_id=user_id,
            title=body.title.strip(),
            icon=body.icon,
            target=body.target,
            position=max((h.position for h in existing), default=-1) + 1,
        )
        self.db.add(habit)
        await self.db.commit()
        return habit

    async def update_habit(
        self, user_id: uuid.UUID, habit_id: uuid.UUID, body: HabitUpdate
    ) -> Habit:
        habit = await self._habit(user_id, habit_id)
        fields = body.model_dump(exclude_unset=True)
        for key in ("title", "icon", "target", "position"):
            if fields.get(key) is not None:
                setattr(habit, key, fields[key])
        if fields.get("archived") is not None:
            habit.archived_at = datetime.now(UTC) if fields["archived"] else None
        await self.db.commit()
        return habit

    async def delete_habit(self, user_id: uuid.UUID, habit_id: uuid.UUID) -> None:
        await self.db.delete(await self._habit(user_id, habit_id))
        await self.db.commit()

    async def check_habit(
        self, user_id: uuid.UUID, habit_id: uuid.UUID, day: date, count: int
    ) -> HabitDay:
        habit = await self._habit(user_id, habit_id)
        if day > (await self.now(user_id)).date():
            raise AppError("Habits are checked for today or earlier.", code="habit_future_day")
        count = min(count, 20)
        if count == 0:
            await self.db.execute(
                delete(HabitCheck).where(HabitCheck.habit_id == habit.id, HabitCheck.day == day)
            )
        else:
            await self.db.execute(
                insert(HabitCheck)
                .values(habit_id=habit.id, day=day, count=count)
                .on_conflict_do_update(index_elements=["habit_id", "day"], set_={"count": count})
            )
        await self.db.commit()
        checks = (await self._checks([habit.id], day, day)).get(habit.id, {})
        met = {d for d, c in checks.items() if c >= habit.target}
        return HabitDay(habit_id=habit.id, count=checks.get(day, 0), streak=streak(met, day))

    # --- notes -------------------------------------------------------------------------

    async def put_note(self, user_id: uuid.UUID, day: date, body: NoteIn) -> NoteOut:
        note = await self.db.get(DayNote, (user_id, day))
        if note is None:
            note = DayNote(user_id=user_id, day=day, plan="", review="")
            self.db.add(note)
        for key, value in body.model_dump(exclude_unset=True).items():
            if key in ("plan", "review"):
                value = (value or "").strip()
            setattr(note, key, value)
        await self.db.commit()
        return NoteOut(plan=note.plan, review=note.review, energy=note.energy, mood=note.mood)


def agent_runs(schedules: list[Schedule], day: date, now: datetime) -> list[AgentRunOut]:
    """The scheduled agent tasks that fall on ``day`` in the owner's zone (``now.tzinfo``).
    An hourly schedule is one entry with its interval, not 24 rows."""
    tz = now.tzinfo
    start = datetime.combine(day, datetime.min.time(), tzinfo=tz)
    end = start + timedelta(days=1)
    out: list[AgentRunOut] = []
    for s in schedules:
        try:
            rule = stored_rule(s)
        except Exception:  # noqa: BLE001 — a broken rule must not break the day view
            logger.warning("planner_schedule_rule_invalid", extra={"schedule_id": str(s.id)})
            continue
        moment = next_after(rule, start - timedelta(seconds=1))
        if moment is None or moment >= end:
            continue
        local = moment.astimezone(tz)
        out.append(
            AgentRunOut(
                schedule_id=s.id,
                title=s.title,
                start_min=local.hour * 60 + local.minute,
                every_hours=rule.interval_hours if rule.kind == "hourly" else None,
            )
        )
    return sorted(out, key=lambda r: r.start_min)
