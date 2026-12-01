"""The weekly loop (Sprint 20): look back at one Monday-to-Sunday week and choose the focus
of the next one.

Everything is derived from ``learning_events``, so the weekly numbers cannot drift from the
daily ones. A plan is the owner's intention for a week — how many days to study, which topic
to focus on — and it sets that week's weekly goal. The review for week W writes the plan for
week W+7; the current week's plan therefore comes from the previous review.

The weekly nudge is deterministic like the daily one: on the configured weekday (Sunday by
default), after the owner's reminder time, once a week, and only when the week has activity
and has not been reviewed yet.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import Conflict, NotFound
from app.learning.retention import (
    DaySlice,
    _day_bounds,
    _due_count,
    _week_start,
    local_date,
    mark_nudges_acted,
    preferences,
    streak_state,
)
from app.models.learning import (
    LearningEvent,
    LearningTopic,
    ReviewCard,
    StudyPreferences,
    WeeklyPlan,
)

WEEK_DAYS = 7
MAX_TOPICS = 3
MAX_GOAL_DAYS = 7
# The review for a week writes the plan for the week after it.
PLAN_AHEAD = timedelta(days=WEEK_DAYS)


@dataclass(frozen=True)
class TopicSlice:
    id: uuid.UUID
    title: str
    reviews: int
    due: int


@dataclass(frozen=True)
class FocusSuggestion:
    topic_id: uuid.UUID
    title: str
    reason: str  # due | recent


@dataclass(frozen=True)
class PlanView:
    week_start: date
    goal_days: int
    focus_topic_id: uuid.UUID | None
    focus_title: str
    focus_note: str
    reviewed_at: datetime


@dataclass(frozen=True)
class WeekData:
    week_start: date
    week_end: date
    is_current: bool
    days: list[DaySlice]
    days_studied: int
    goal_days: int
    goal_met: bool
    minutes: int
    reviews: int
    sessions: int
    project_minutes: int
    project_actions: int
    best_day: date | None
    best_day_minutes: int
    streak_current: int
    streak_longest: int
    streak_freezes: int
    topics: list[TopicSlice]
    plan: PlanView | None
    next_plan: PlanView | None
    suggestion: FocusSuggestion | None


@dataclass(frozen=True)
class WeeklyDue:
    week_start: date
    days_studied: int
    goal_days: int
    minutes: int
    reviews: int
    due: int


async def plan_for(
    db: AsyncSession,
    user_id: uuid.UUID,
    week_start: date,
    *,
    lock: bool = False,
) -> WeeklyPlan | None:
    query = select(WeeklyPlan).where(
        WeeklyPlan.user_id == user_id,
        WeeklyPlan.week_start == week_start,
    )
    if lock:
        query = query.with_for_update()
    return (await db.execute(query)).scalar_one_or_none()


async def _plan_view(
    db: AsyncSession, user_id: uuid.UUID, plan: WeeklyPlan | None
) -> PlanView | None:
    if plan is None:
        return None
    title = ""
    if plan.focus_topic_id is not None:
        title = (
            await db.execute(
                select(LearningTopic.title).where(
                    LearningTopic.id == plan.focus_topic_id,
                    LearningTopic.user_id == user_id,
                )
            )
        ).scalar_one_or_none() or ""
    return PlanView(
        week_start=plan.week_start,
        goal_days=plan.goal_days,
        focus_topic_id=plan.focus_topic_id,
        focus_title=title,
        focus_note=plan.focus_note,
        reviewed_at=plan.reviewed_at,
    )


async def plan_view_for_week(
    db: AsyncSession, user_id: uuid.UUID, week_start: date
) -> PlanView | None:
    return await _plan_view(db, user_id, await plan_for(db, user_id, week_start))


async def _topics(
    db: AsyncSession, user_id: uuid.UUID, start: datetime, end: datetime, now: datetime
) -> list[TopicSlice]:
    rows = (
        await db.execute(
            select(LearningTopic.id, LearningTopic.title, func.count(LearningEvent.id))
            .join(ReviewCard, ReviewCard.id == LearningEvent.ref_id)
            .join(LearningTopic, LearningTopic.id == ReviewCard.topic_id)
            .where(
                LearningEvent.user_id == user_id,
                LearningEvent.kind == "review",
                LearningEvent.occurred_at >= start,
                LearningEvent.occurred_at < end,
                LearningTopic.user_id == user_id,
            )
            .group_by(LearningTopic.id)
            .order_by(func.count(LearningEvent.id).desc(), LearningTopic.title.asc())
            .limit(MAX_TOPICS)
        )
    ).all()
    if not rows:
        return []
    ids = [row[0] for row in rows]
    due_rows = (
        await db.execute(
            select(ReviewCard.topic_id, func.count())
            .where(
                ReviewCard.user_id == user_id,
                ReviewCard.due <= now,
                ReviewCard.topic_id.in_(ids),
            )
            .group_by(ReviewCard.topic_id)
        )
    ).all()
    due = {topic_id: int(count) for topic_id, count in due_rows}
    return [
        TopicSlice(id=topic_id, title=title, reviews=int(reviews), due=due.get(topic_id, 0))
        for topic_id, title, reviews in rows
    ]


async def _suggestion(
    db: AsyncSession,
    user_id: uuid.UUID,
    now: datetime,
    topics: list[TopicSlice],
) -> FocusSuggestion | None:
    """Most overdue topic first; otherwise the topic reviewed most this week."""
    row = (
        await db.execute(
            select(LearningTopic.id, LearningTopic.title, func.count(ReviewCard.id))
            .join(ReviewCard, ReviewCard.topic_id == LearningTopic.id)
            .where(
                LearningTopic.user_id == user_id,
                LearningTopic.status == "active",
                ReviewCard.due <= now,
            )
            .group_by(LearningTopic.id)
            .order_by(func.count(ReviewCard.id).desc(), LearningTopic.title.asc())
            .limit(1)
        )
    ).first()
    if row is not None and int(row[2]) > 0:
        return FocusSuggestion(topic_id=row[0], title=row[1], reason="due")
    if topics:
        return FocusSuggestion(topic_id=topics[0].id, title=topics[0].title, reason="recent")
    return None


async def weekly_data(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    week_start: date | None = None,
    now: datetime | None = None,
) -> WeekData:
    now = now or datetime.now(UTC)
    prefs = await preferences(db, user_id)
    current = _week_start(local_date(prefs, now))
    week_start = _week_start(week_start) if week_start is not None else current
    start, _ = _day_bounds(prefs, week_start)
    _, end = _day_bounds(prefs, week_start + timedelta(days=WEEK_DAYS))
    rows = (
        await db.execute(
            select(
                LearningEvent.kind,
                LearningEvent.minutes,
                LearningEvent.occurred_at,
            ).where(
                LearningEvent.user_id == user_id,
                LearningEvent.occurred_at >= start,
                LearningEvent.occurred_at < end,
            )
        )
    ).all()

    minutes = {week_start + timedelta(days=i): 0 for i in range(WEEK_DAYS)}
    studied = {day: False for day in minutes}
    reviews = sessions = project_minutes = project_actions = 0
    for kind, spent, at in rows:
        day = local_date(prefs, at)
        if day not in minutes:
            continue
        studied[day] = True
        minutes[day] += int(spent)
        if kind == "review":
            reviews += 1
        elif kind == "session":
            sessions += 1
        elif kind == "project":
            project_minutes += int(spent)
            project_actions += 1
    days = [DaySlice(day, minutes[day], studied[day]) for day in sorted(minutes)]
    days_studied = sum(1 for day in days if day.studied)
    best = max(days, key=lambda day: day.minutes, default=None)
    plan = await plan_view_for_week(db, user_id, week_start)
    next_plan = await plan_view_for_week(db, user_id, week_start + PLAN_AHEAD)
    goal_days = plan.goal_days if plan is not None else prefs.weekly_goal_days
    topics = await _topics(db, user_id, start, end, now)
    state = await streak_state(db, user_id, settings)
    return WeekData(
        week_start=week_start,
        week_end=week_start + timedelta(days=WEEK_DAYS - 1),
        is_current=week_start == current,
        days=days,
        days_studied=days_studied,
        goal_days=goal_days,
        goal_met=days_studied >= goal_days,
        minutes=sum(day.minutes for day in days),
        reviews=reviews,
        sessions=sessions,
        project_minutes=project_minutes,
        project_actions=project_actions,
        best_day=best.day if best is not None and best.minutes > 0 else None,
        best_day_minutes=best.minutes if best is not None else 0,
        streak_current=state.current,
        streak_longest=state.longest,
        streak_freezes=state.freezes,
        topics=topics,
        plan=plan,
        next_plan=next_plan,
        suggestion=await _suggestion(db, user_id, now, topics),
    )


async def save_weekly_plan(
    db: AsyncSession,
    user_id: uuid.UUID,
    week_start: date,
    goal_days: int,
    focus_topic_id: uuid.UUID | None,
    focus_note: str,
    *,
    now: datetime | None = None,
) -> PlanView:
    """Review a week and write the plan for the one after it.

    Only the current week (a review at its end) and the previous week (a late review on
    Monday) can be saved; this keeps old weeks from being rewritten by accident.
    """
    now = now or datetime.now(UTC)
    prefs = await preferences(db, user_id)
    current = _week_start(local_date(prefs, now))
    reviewed = _week_start(week_start)
    if reviewed not in (current, current - timedelta(days=WEEK_DAYS)):
        raise Conflict("Only the current or the previous week can be reviewed.")
    if focus_topic_id is not None:
        topic = await db.get(LearningTopic, focus_topic_id)
        if topic is None or topic.user_id != user_id:
            raise NotFound("Topic not found.")
    target = reviewed + PLAN_AHEAD
    plan = await plan_for(db, user_id, target, lock=True)
    if plan is None:
        plan = WeeklyPlan(user_id=user_id, week_start=target)
        db.add(plan)
    plan.goal_days = max(1, min(goal_days, MAX_GOAL_DAYS))
    plan.focus_topic_id = focus_topic_id
    plan.focus_note = focus_note.strip()
    plan.reviewed_at = now
    await db.flush()
    await mark_nudges_acted(db, user_id, now)
    view = await _plan_view(db, user_id, plan)
    assert view is not None  # the plan was just flushed
    return view


async def weekly_due(
    db: AsyncSession,
    user_id: uuid.UUID,
    prefs: StudyPreferences,
    now: datetime,
) -> WeeklyDue | None:
    """The week that ended today, if it has activity and has not been reviewed yet."""
    week_start = _week_start(local_date(prefs, now))
    if await plan_for(db, user_id, week_start + PLAN_AHEAD) is not None:
        return None  # this week's review is already saved
    start, _ = _day_bounds(prefs, week_start)
    _, end = _day_bounds(prefs, week_start + timedelta(days=WEEK_DAYS))
    rows = (
        await db.execute(
            select(LearningEvent.kind, LearningEvent.minutes, LearningEvent.occurred_at).where(
                LearningEvent.user_id == user_id,
                LearningEvent.occurred_at >= start,
                LearningEvent.occurred_at < end,
            )
        )
    ).all()
    if not rows:
        return None
    days = {local_date(prefs, at) for _, _, at in rows}
    plan = await plan_for(db, user_id, week_start)
    goal_days = plan.goal_days if plan is not None else prefs.weekly_goal_days
    return WeeklyDue(
        week_start=week_start,
        days_studied=len(days),
        goal_days=goal_days,
        minutes=sum(int(spent) for _, spent, _ in rows),
        reviews=sum(1 for kind, _, _ in rows if kind == "review"),
        due=await _due_count(db, user_id, now),
    )
