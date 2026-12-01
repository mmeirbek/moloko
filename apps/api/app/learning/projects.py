"""The project loop (Sprint 21): one real thing the owner wants to ship, broken into small
steps planned by week.

The third loop connects the daily and weekly habit to an outcome. A project has a definition
of done (``goal``), a deadline and milestones; a milestone belongs to a Monday-to-Sunday week,
so the weekly card can show what "done" means this week. Logging work is a learning event of
kind ``project``, so it counts for the streak and the weekly minutes exactly like a review.

One active project at a time by default (``LEARNING_MAX_ACTIVE_PROJECTS``): the point is to
ship, not to collect plans. Shipping is a learning event too — it marks the day and stays in
the history even if the project is deleted later.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.learning.retention import (
    _day_bounds,
    _week_start,
    local_date,
    preferences,
    record_event,
)
from app.models.learning import LearningEvent, LearningProject, ProjectMilestone, StudyPreferences

MAX_MILESTONES = 100
MAX_WORK_MINUTES = 180
WEEK_DAYS = 7
STATUSES = ("active", "paused", "shipped")


@dataclass(frozen=True)
class MilestoneView:
    id: uuid.UUID
    title: str
    week_start: date | None
    done_at: datetime | None
    position: int

    @property
    def done(self) -> bool:
        return self.done_at is not None


@dataclass(frozen=True)
class ProjectView:
    id: uuid.UUID
    title: str
    goal: str
    status: str
    deadline: date | None
    shipped_at: datetime | None
    last_worked_at: datetime | None
    created_at: datetime
    milestones: list[MilestoneView]
    done: int
    total: int
    next_milestone: MilestoneView | None
    focus_milestone: MilestoneView | None
    focus_is_overdue: bool
    overdue: int
    days_left: int | None
    minutes_week: int
    minutes_total: int
    actions_week: int


@dataclass(frozen=True)
class ProjectBrief:
    """The one line the Today panel needs to point at the project loop."""

    id: uuid.UUID
    title: str
    milestone_id: uuid.UUID | None
    milestone_title: str
    milestone_week_start: date | None
    overdue: bool
    done: int
    total: int
    deadline: date | None
    days_left: int | None


async def _project(
    db: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID, *, lock: bool = False
) -> LearningProject:
    query = select(LearningProject).where(
        LearningProject.id == project_id, LearningProject.user_id == user_id
    )
    if lock:
        query = query.with_for_update()
    project = (await db.execute(query)).scalar_one_or_none()
    if project is None:
        raise NotFound("Project not found.")
    return project


async def _milestones(
    db: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID
) -> list[ProjectMilestone]:
    return list(
        (
            await db.execute(
                select(ProjectMilestone)
                .where(
                    ProjectMilestone.user_id == user_id,
                    ProjectMilestone.project_id == project_id,
                )
                .order_by(
                    ProjectMilestone.week_start.asc().nulls_last(),
                    ProjectMilestone.position.asc(),
                    ProjectMilestone.created_at.asc(),
                )
            )
        ).scalars()
    )


async def _event_stats(
    db: AsyncSession,
    user_id: uuid.UUID,
    project_id: uuid.UUID,
    start: datetime,
    end: datetime,
) -> tuple[int, int]:
    """(minutes, events) of project work in a window."""
    minutes, count = (
        await db.execute(
            select(
                func.coalesce(func.sum(LearningEvent.minutes), 0),
                func.count(LearningEvent.id),
            ).where(
                LearningEvent.user_id == user_id,
                LearningEvent.kind == "project",
                LearningEvent.ref_id == project_id,
                LearningEvent.occurred_at >= start,
                LearningEvent.occurred_at < end,
            )
        )
    ).one()
    return int(minutes), int(count)


async def _total_minutes(db: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID) -> int:
    return int(
        (
            await db.execute(
                select(func.coalesce(func.sum(LearningEvent.minutes), 0)).where(
                    LearningEvent.user_id == user_id,
                    LearningEvent.kind == "project",
                    LearningEvent.ref_id == project_id,
                )
            )
        ).scalar()
        or 0
    )


def _milestone_view(row: ProjectMilestone) -> MilestoneView:
    return MilestoneView(
        id=row.id,
        title=row.title,
        week_start=row.week_start,
        done_at=row.done_at,
        position=row.position,
    )


def _days_left(deadline: date | None, today: date) -> int | None:
    return (deadline - today).days if deadline is not None else None


async def _view(
    db: AsyncSession,
    project: LearningProject,
    prefs: StudyPreferences,
    now: datetime,
) -> ProjectView:
    rows = await _milestones(db, project.user_id, project.id)
    milestones = [_milestone_view(row) for row in rows]
    undone = [row for row in rows if row.done_at is None]
    today = local_date(prefs, now)
    week = _week_start(today)
    start, _ = _day_bounds(prefs, week)
    _, end = _day_bounds(prefs, week + timedelta(days=WEEK_DAYS))
    minutes, actions = await _event_stats(db, project.user_id, project.id, start, end)
    this_week = next(
        (row for row in undone if row.week_start is not None and row.week_start == week), None
    )
    overdue = [row for row in undone if row.week_start is not None and row.week_start < week]
    focus = this_week if this_week is not None else (overdue[0] if overdue else None)
    return ProjectView(
        id=project.id,
        title=project.title,
        goal=project.goal,
        status=project.status,
        deadline=project.deadline,
        shipped_at=project.shipped_at,
        last_worked_at=project.last_worked_at,
        created_at=project.created_at,
        milestones=milestones,
        done=len(rows) - len(undone),
        total=len(rows),
        next_milestone=_milestone_view(undone[0]) if undone else None,
        focus_milestone=_milestone_view(focus) if focus is not None else None,
        focus_is_overdue=this_week is None and bool(overdue),
        overdue=len(overdue),
        days_left=_days_left(project.deadline, today),
        minutes_week=minutes,
        minutes_total=await _total_minutes(db, project.user_id, project.id),
        actions_week=actions,
    )


async def list_projects(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> list[ProjectView]:
    now = now or datetime.now(UTC)
    prefs = await preferences(db, user_id)
    order = case(
        (LearningProject.status == "active", 0),
        (LearningProject.status == "paused", 1),
        else_=2,
    )
    rows = list(
        (
            await db.execute(
                select(LearningProject)
                .where(LearningProject.user_id == user_id)
                .order_by(order, LearningProject.created_at.desc())
            )
        ).scalars()
    )
    return [await _view(db, row, prefs, now) for row in rows]


async def project_brief(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> ProjectBrief | None:
    """The active project and the milestone Today should point at, if any."""
    now = now or datetime.now(UTC)
    project = (
        await db.execute(
            select(LearningProject)
            .where(
                LearningProject.user_id == user_id,
                LearningProject.status == "active",
            )
            .order_by(
                LearningProject.last_worked_at.desc().nulls_last(),
                LearningProject.created_at.desc(),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if project is None:
        return None
    prefs = await preferences(db, user_id)
    view = await _view(db, project, prefs, now)
    focus = view.focus_milestone
    return ProjectBrief(
        id=view.id,
        title=view.title,
        milestone_id=focus.id if focus is not None else None,
        milestone_title=focus.title if focus is not None else "",
        milestone_week_start=focus.week_start if focus is not None else None,
        overdue=view.focus_is_overdue,
        done=view.done,
        total=view.total,
        deadline=view.deadline,
        days_left=view.days_left,
    )


async def _active_count(db: AsyncSession, user_id: uuid.UUID) -> int:
    return int(
        (
            await db.execute(
                select(func.count(LearningProject.id)).where(
                    LearningProject.user_id == user_id,
                    LearningProject.status == "active",
                )
            )
        ).scalar()
        or 0
    )


async def _check_active_limit(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    allow_project: uuid.UUID | None = None,
) -> None:
    active = await _active_count(db, user_id)
    if allow_project is not None:
        current = await _project(db, user_id, allow_project, lock=True)
        if current.status == "active":
            active -= 1
    if active >= settings.learning_max_active_projects:
        raise Conflict("Ship or pause the current project before starting another.")


async def create_project(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    title: str,
    goal: str = "",
    deadline: date | None = None,
    now: datetime | None = None,
) -> ProjectView:
    now = now or datetime.now(UTC)
    title = title.strip()
    if not title:
        raise AppError("The project needs a title.")
    await _check_active_limit(db, user_id, settings)
    project = LearningProject(
        user_id=user_id,
        title=title,
        goal=goal.strip(),
        deadline=deadline,
    )
    db.add(project)
    await db.flush()
    prefs = await preferences(db, user_id)
    return await _view(db, project, prefs, now)


async def update_project(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    project_id: uuid.UUID,
    *,
    title: str | None = None,
    goal: str | None = None,
    status: str | None = None,
    deadline: date | None = None,
    deadline_set: bool = False,
    now: datetime | None = None,
) -> ProjectView:
    now = now or datetime.now(UTC)
    project = await _project(db, user_id, project_id, lock=True)
    if project.status == "shipped":
        raise Conflict("A shipped project cannot be changed.")
    if title is not None:
        title = title.strip()
        if not title:
            raise AppError("The project needs a title.")
        project.title = title
    if goal is not None:
        project.goal = goal.strip()
    if deadline_set:
        project.deadline = deadline
    if status is not None:
        if status not in STATUSES:
            raise AppError("Unknown project status.")
        if status == "shipped":
            raise Conflict("Use the ship action to finish a project.")
        if status != project.status:
            if status == "active":
                await _check_active_limit(db, user_id, settings, allow_project=project.id)
            project.status = status
    await db.flush()
    prefs = await preferences(db, user_id)
    return await _view(db, project, prefs, now)


async def delete_project(db: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID) -> None:
    project = await _project(db, user_id, project_id)
    await db.delete(project)
    await db.flush()


async def add_milestone(
    db: AsyncSession,
    user_id: uuid.UUID,
    project_id: uuid.UUID,
    *,
    title: str,
    week_start: date | None = None,
    now: datetime | None = None,
) -> ProjectView:
    now = now or datetime.now(UTC)
    project = await _project(db, user_id, project_id, lock=True)
    if project.status == "shipped":
        raise Conflict("A shipped project cannot be changed.")
    title = title.strip()
    if not title:
        raise AppError("The milestone needs a title.")
    rows = await _milestones(db, user_id, project_id)
    if len(rows) >= MAX_MILESTONES:
        raise Conflict("This project already has enough milestones.")
    position = max((row.position for row in rows), default=-1) + 1
    db.add(
        ProjectMilestone(
            user_id=user_id,
            project_id=project_id,
            title=title,
            week_start=_week_start(week_start) if week_start is not None else None,
            position=position,
        )
    )
    await db.flush()
    prefs = await preferences(db, user_id)
    return await _view(db, project, prefs, now)


async def set_milestone_done(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    project_id: uuid.UUID,
    milestone_id: uuid.UUID,
    *,
    done: bool,
    now: datetime | None = None,
) -> ProjectView:
    now = now or datetime.now(UTC)
    project = await _project(db, user_id, project_id)
    if project.status == "shipped":
        raise Conflict("A shipped project cannot be changed.")
    milestone = (
        await db.execute(
            select(ProjectMilestone)
            .where(
                ProjectMilestone.id == milestone_id,
                ProjectMilestone.project_id == project_id,
                ProjectMilestone.user_id == user_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if milestone is None:
        raise NotFound("Milestone not found.")
    if done and milestone.done_at is None:
        milestone.done_at = now
        # Finishing a step is progress: it marks the day in the streak and the weekly card.
        await record_event(
            db,
            user_id,
            "project",
            settings,
            ref_id=project.id,
            data={"action": "milestone", "milestone_id": str(milestone.id)},
            now=now,
        )
    elif not done:
        milestone.done_at = None
    await db.flush()
    prefs = await preferences(db, user_id)
    return await _view(db, project, prefs, now)


async def delete_milestone(
    db: AsyncSession,
    user_id: uuid.UUID,
    project_id: uuid.UUID,
    milestone_id: uuid.UUID,
) -> None:
    project = await _project(db, user_id, project_id)
    if project.status == "shipped":
        raise Conflict("A shipped project cannot be changed.")
    milestone = (
        await db.execute(
            select(ProjectMilestone).where(
                ProjectMilestone.id == milestone_id,
                ProjectMilestone.project_id == project_id,
                ProjectMilestone.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if milestone is None:
        raise NotFound("Milestone not found.")
    await db.delete(milestone)
    await db.flush()


async def log_work(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    project_id: uuid.UUID,
    *,
    minutes: int,
    now: datetime | None = None,
) -> ProjectView:
    now = now or datetime.now(UTC)
    project = await _project(db, user_id, project_id, lock=True)
    if project.status != "active":
        raise Conflict("Only an active project takes work.")
    if not 1 <= minutes <= MAX_WORK_MINUTES:
        raise AppError(f"Work must be between 1 and {MAX_WORK_MINUTES} minutes.")
    project.last_worked_at = now
    await record_event(
        db,
        user_id,
        "project",
        settings,
        minutes=minutes,
        ref_id=project.id,
        data={"action": "work"},
        now=now,
    )
    prefs = await preferences(db, user_id)
    return await _view(db, project, prefs, now)


async def ship_project(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    project_id: uuid.UUID,
    *,
    now: datetime | None = None,
) -> ProjectView:
    now = now or datetime.now(UTC)
    project = await _project(db, user_id, project_id, lock=True)
    if project.status == "shipped":
        prefs = await preferences(db, user_id)
        return await _view(db, project, prefs, now)
    project.status = "shipped"
    project.shipped_at = now
    await record_event(
        db,
        user_id,
        "project",
        settings,
        ref_id=project.id,
        data={"action": "shipped"},
        now=now,
    )
    await db.flush()
    prefs = await preferences(db, user_id)
    return await _view(db, project, prefs, now)
