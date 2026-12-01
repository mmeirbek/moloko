"""The retention loop (Sprint 19).

* **Today** — one payload for the Learning page: due cards, what was done today, the streak,
  the weekly goal and the next useful action.
* **Events** — every review and focus session appends to ``learning_events``; streaks, minutes
  and goals are derived from that log, so deleting a card never rewrites history. A review
  counts as one minute (the smallest unit); a focus session adds its real minutes.
* **Streak** — counted in the owner's time zone. One missed day is covered by a freeze token
  (two by default, one earned per full week, never more than the cap).
* **Reminder** — deterministic, no model call: at most one nudge a day, after the owner's
  reminder time, outside quiet hours, and only when there is something to do. Two or more
  missed days turn it into a five-minute comeback. Three ignored nudges in a row silence it
  for ``LEARNING_REMINDER_BACKOFF_DAYS``.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import NotFound
from app.events import bus
from app.models.learning import (
    LearningEvent,
    LearningTopic,
    NotificationLog,
    ReviewCard,
    StreakState,
    StudyPreferences,
    StudySession,
)

if TYPE_CHECKING:
    from app.learning.projects import ProjectBrief

logger = logging.getLogger("moloko.learning.retention")

DEFAULT_TIMEZONE = "UTC"
MAX_SESSION_MINUTES = 180
MAX_DUE_IN_TODAY = 20
WEEK_DAYS = 7
# A nudge is "acted on" when a learning event follows it within this window.
ACTED_WINDOW = timedelta(days=2)


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_TIMEZONE)


def _hm(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def local_now(prefs: StudyPreferences, now: datetime) -> datetime:
    return now.astimezone(_zone(prefs.timezone))


def local_date(prefs: StudyPreferences, now: datetime) -> date:
    return local_now(prefs, now).date()


def in_quiet_hours(prefs: StudyPreferences, now: datetime) -> bool:
    current = local_now(prefs, now).time()
    start, end = _hm(prefs.quiet_start), _hm(prefs.quiet_end)
    if start == end:
        return False
    return start <= current < end if start < end else (current >= start or current < end)


def _midnight(prefs: StudyPreferences, day: date) -> datetime:
    return datetime.combine(day, time(0, 0), tzinfo=_zone(prefs.timezone)).astimezone(UTC)


def _day_bounds(prefs: StudyPreferences, day: date) -> tuple[datetime, datetime]:
    return _midnight(prefs, day), _midnight(prefs, day + timedelta(days=1))


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


async def preferences(
    db: AsyncSession, user_id: uuid.UUID, *, lock: bool = False
) -> StudyPreferences:
    """The owner's study settings, created with defaults on first use."""
    query = select(StudyPreferences).where(StudyPreferences.user_id == user_id)
    if lock:
        query = query.with_for_update()
    row = (await db.execute(query)).scalar_one_or_none()
    if row is None:
        row = StudyPreferences(user_id=user_id)
        db.add(row)
        await db.flush()
    return row


async def streak_state(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    lock: bool = False,
) -> StreakState:
    query = select(StreakState).where(StreakState.user_id == user_id)
    if lock:
        query = query.with_for_update()
    row = (await db.execute(query)).scalar_one_or_none()
    if row is None:
        row = StreakState(user_id=user_id, freezes=settings.learning_streak_freezes)
        db.add(row)
        await db.flush()
    return row


def next_reminder_at(
    prefs: StudyPreferences, now: datetime, *, studied_today: bool
) -> datetime | None:
    """When the next nudge could arrive (UTC), or None when reminders are off."""
    if not prefs.reminders_enabled:
        return None
    local = local_now(prefs, now)
    candidate = datetime.combine(local.date(), _hm(prefs.reminder_time), tzinfo=local.tzinfo)
    if studied_today or candidate <= local:
        candidate += timedelta(days=1)
    return candidate.astimezone(UTC)


async def record_event(
    db: AsyncSession,
    user_id: uuid.UUID,
    kind: str,
    settings: Settings,
    *,
    minutes: int = 0,
    ref_id: uuid.UUID | None = None,
    data: dict[str, object] | None = None,
    now: datetime | None = None,
) -> LearningEvent:
    """Append an activity, move the streak and mark recent nudges as acted on."""
    now = now or datetime.now(UTC)
    # A review is the smallest unit of study: it counts as one minute of activity.
    minutes = 1 if kind == "review" and not minutes else minutes
    prefs = await preferences(db, user_id)
    event = LearningEvent(
        user_id=user_id,
        kind=kind,
        minutes=max(0, min(minutes, MAX_SESSION_MINUTES)),
        ref_id=ref_id,
        occurred_at=now,
        data=data or {},
    )
    db.add(event)
    await db.flush()
    await mark_nudges_acted(db, user_id, now)
    if kind == "review":
        session = await open_session(db, user_id)
        if session is not None:
            session.cards_reviewed += 1
    await _touch_streak(db, user_id, prefs, settings, now=now)
    return event


async def _touch_streak(
    db: AsyncSession,
    user_id: uuid.UUID,
    prefs: StudyPreferences,
    settings: Settings,
    *,
    now: datetime,
) -> StreakState:
    state = await streak_state(db, user_id, settings, lock=True)
    today = local_date(prefs, now)
    last = state.last_study_date
    if last is not None and last >= today:
        return state
    if last is None:
        state.current = 1
    else:
        gap = (today - last).days
        if gap == 1:
            state.current += 1
        elif gap == 2 and state.freezes > 0:
            # One missed day: spend a freeze and keep the streak alive.
            state.freezes -= 1
            state.freeze_used_on = last + timedelta(days=1)
            state.current += 1
        else:
            state.current = 1
    state.longest = max(state.longest, state.current)
    if state.current % WEEK_DAYS == 0 and state.freezes < settings.learning_streak_freezes:
        state.freezes += 1
    state.last_study_date = today
    return state


async def mark_nudges_acted(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    """The owner did something: recent nudges were not ignored."""
    await db.execute(
        update(NotificationLog)
        .where(
            NotificationLog.user_id == user_id,
            NotificationLog.acted_at.is_(None),
            NotificationLog.sent_at <= now,
            NotificationLog.sent_at >= now - ACTED_WINDOW,
        )
        .values(acted_at=now)
    )


async def open_session(db: AsyncSession, user_id: uuid.UUID) -> StudySession | None:
    return (
        await db.execute(
            select(StudySession)
            .where(
                StudySession.user_id == user_id,
                StudySession.completed.is_(False),
                StudySession.ended_at.is_(None),
            )
            .order_by(StudySession.started_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def start_session(
    db: AsyncSession, user_id: uuid.UUID, kind: str = "review", *, now: datetime | None = None
) -> StudySession:
    """Start a focus session; an already open one is returned instead of stacking."""
    existing = await open_session(db, user_id)
    if existing is not None:
        return existing
    session = StudySession(user_id=user_id, kind=kind, started_at=now or datetime.now(UTC))
    db.add(session)
    await db.flush()
    return session


async def finish_session(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    settings: Settings,
    *,
    minutes: int | None = None,
    now: datetime | None = None,
) -> StudySession:
    session = await db.get(StudySession, session_id)
    if session is None or session.user_id != user_id:
        raise NotFound("Session not found.")
    if session.completed:
        return session
    now = now or datetime.now(UTC)
    elapsed = int((now - session.started_at).total_seconds() // 60)
    session.minutes = max(1, min(minutes if minutes is not None else elapsed, MAX_SESSION_MINUTES))
    session.ended_at = now
    session.completed = True
    await record_event(
        db,
        user_id,
        "session",
        settings,
        minutes=session.minutes,
        ref_id=session.id,
        data={"session_kind": session.kind},
        now=now,
    )
    return session


@dataclass(frozen=True)
class DaySlice:
    day: date
    minutes: int
    studied: bool


@dataclass(frozen=True)
class TodayData:
    day: date
    due: int
    reviewed_today: int
    minutes_today: int
    current_streak: int
    longest_streak: int
    freezes: int
    studied_today: bool
    last_study_date: date | None
    daily_goal_minutes: int
    weekly_goal_days: int
    days_studied_week: int
    week_focus: str
    week: list[DaySlice]
    missed_days: int
    next_action: str
    project: ProjectBrief | None
    cards: list[tuple[ReviewCard, str]]
    session: StudySession | None
    preferences: StudyPreferences
    next_reminder_at: datetime | None


async def _due_count(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> int:
    return int(
        (
            await db.execute(
                select(func.count())
                .select_from(ReviewCard)
                .join(LearningTopic, LearningTopic.id == ReviewCard.topic_id)
                .where(
                    ReviewCard.user_id == user_id,
                    ReviewCard.due <= now,
                    LearningTopic.status == "active",
                )
            )
        ).scalar()
        or 0
    )


async def _week_slices(
    db: AsyncSession,
    user_id: uuid.UUID,
    prefs: StudyPreferences,
    *,
    now: datetime,
) -> tuple[list[DaySlice], int, int]:
    """(Monday-to-Sunday slices, reviewed today, minutes today)."""
    today = local_date(prefs, now)
    monday = _week_start(today)
    start, _ = _day_bounds(prefs, monday)
    _, end = _day_bounds(prefs, monday + timedelta(days=WEEK_DAYS))
    rows = await db.execute(
        select(LearningEvent.kind, LearningEvent.minutes, LearningEvent.occurred_at).where(
            LearningEvent.user_id == user_id,
            LearningEvent.occurred_at >= start,
            LearningEvent.occurred_at < end,
        )
    )
    minutes = {monday + timedelta(days=i): 0 for i in range(WEEK_DAYS)}
    studied = {day: False for day in minutes}
    reviewed_today = 0
    for kind, spent, at in rows.all():
        day = local_date(prefs, at)
        if day not in minutes:
            continue
        studied[day] = True
        minutes[day] += int(spent)
        if day == today and kind == "review":
            reviewed_today += 1
    slices = [DaySlice(day, minutes[day], studied[day]) for day in sorted(minutes)]
    return slices, reviewed_today, minutes[today]


async def today_data(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> TodayData:
    from app.learning.projects import project_brief
    from app.learning.service import due_cards
    from app.learning.weekly import plan_view_for_week

    now = now or datetime.now(UTC)
    prefs = await preferences(db, user_id)
    state = await streak_state(db, user_id, settings)
    today = local_date(prefs, now)
    # The weekly review sets the next week's goal and focus; the plan overrides the default.
    week_plan = await plan_view_for_week(db, user_id, _week_start(today))
    weekly_goal_days = week_plan.goal_days if week_plan else prefs.weekly_goal_days
    week_focus = (week_plan.focus_title or week_plan.focus_note) if week_plan is not None else ""
    brief = await project_brief(db, user_id, settings, now=now)
    studied_today = state.last_study_date == today
    missed_days = (
        0 if state.last_study_date is None else max(0, (today - state.last_study_date).days - 1)
    )
    cards = await due_cards(db, user_id, now=now, limit=MAX_DUE_IN_TODAY)
    due = await _due_count(db, user_id, now)
    week, reviewed_today, minutes_today = await _week_slices(db, user_id, prefs, now=now)
    days_studied = sum(1 for day in week if day.studied)
    comeback = prefs.comeback_enabled and missed_days >= settings.learning_comeback_after_days
    if comeback:
        next_action = "comeback"
    elif due:
        next_action = "review"
    elif minutes_today >= prefs.daily_goal_minutes:
        next_action = "done"
    elif brief is not None and brief.milestone_id is not None:
        next_action = "project"
    else:
        next_action = "session"
    return TodayData(
        day=today,
        due=due,
        reviewed_today=reviewed_today,
        minutes_today=minutes_today,
        current_streak=state.current,
        longest_streak=state.longest,
        freezes=state.freezes,
        studied_today=studied_today,
        last_study_date=state.last_study_date,
        daily_goal_minutes=prefs.daily_goal_minutes,
        weekly_goal_days=weekly_goal_days,
        days_studied_week=days_studied,
        week_focus=week_focus,
        week=week,
        missed_days=missed_days,
        next_action=next_action,
        project=brief,
        cards=cards,
        session=await open_session(db, user_id),
        preferences=prefs,
        next_reminder_at=next_reminder_at(prefs, now, studied_today=studied_today),
    )


@dataclass(frozen=True)
class ReminderPlan:
    kind: str  # study_reminder | comeback | weekly_review
    due: int
    streak: int
    missed_days: int
    dedupe_key: str
    # Weekly review: week_start, days_studied, goal_days, minutes, reviews. Merged into the
    # notification payload, so new kinds do not change the log or the bus signature.
    extra: dict[str, object] = field(default_factory=dict)


async def _already_sent(db: AsyncSession, user_id: uuid.UUID, dedupe_key: str) -> bool:
    return (
        await db.execute(
            select(NotificationLog.id)
            .where(
                NotificationLog.user_id == user_id,
                NotificationLog.dedupe_key == dedupe_key,
            )
            .limit(1)
        )
    ).first() is not None


async def _sent_today(
    db: AsyncSession, user_id: uuid.UUID, prefs: StudyPreferences, day: date
) -> bool:
    """At most one nudge a day, whatever its kind: the weekly review replaces the daily one."""
    start, end = _day_bounds(prefs, day)
    return (
        await db.execute(
            select(NotificationLog.id)
            .where(
                NotificationLog.user_id == user_id,
                NotificationLog.sent_at >= start,
                NotificationLog.sent_at < end,
            )
            .limit(1)
        )
    ).first() is not None


async def _backoff_active(
    db: AsyncSession, user_id: uuid.UUID, settings: Settings, now: datetime
) -> bool:
    if not await _ignored_in_a_row(db, user_id, settings.learning_reminder_backoff_after):
        return False
    last = (
        await db.execute(
            select(NotificationLog.sent_at)
            .where(NotificationLog.user_id == user_id)
            .order_by(NotificationLog.sent_at.desc())
            .limit(1)
        )
    ).scalar_one()
    return now < last + timedelta(days=settings.learning_reminder_backoff_days)


async def _ignored_in_a_row(db: AsyncSession, user_id: uuid.UUID, count: int) -> bool:
    """True when the last ``count`` nudges before today were all ignored."""
    rows = list(
        (
            await db.execute(
                select(NotificationLog)
                .where(NotificationLog.user_id == user_id)
                .order_by(NotificationLog.sent_at.desc())
                .limit(count)
            )
        ).scalars()
    )
    return len(rows) >= count and all(row.acted_at is None for row in rows)


async def decide_reminder(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> ReminderPlan | None:
    """The deterministic nudge decision: no model call, at most one a day."""
    if not settings.learning_reminder_enabled:
        return None
    now = now or datetime.now(UTC)
    prefs = await preferences(db, user_id)
    if not prefs.reminders_enabled or in_quiet_hours(prefs, now):
        return None
    local = local_now(prefs, now)
    if local.time() < _hm(prefs.reminder_time):
        return None
    today = local.date()
    if await _sent_today(db, user_id, prefs, today):
        return None
    if await _backoff_active(db, user_id, settings, now):
        return None
    state = await streak_state(db, user_id, settings)

    # The weekly loop: on the chosen weekday the review replaces the daily nudge. It needs
    # activity in the week; a week with nothing to look back on is the daily comeback's job.
    if (
        settings.learning_weekly_review_enabled
        and local.weekday() == settings.learning_weekly_review_day
    ):
        from app.learning.weekly import weekly_due

        weekly = await weekly_due(db, user_id, prefs, now)
        if weekly is not None:
            dedupe_key = f"weekly_review:{weekly.week_start.isoformat()}"
            if not await _already_sent(db, user_id, dedupe_key):
                return ReminderPlan(
                    kind="weekly_review",
                    due=weekly.due,
                    streak=state.current,
                    missed_days=0,
                    dedupe_key=dedupe_key,
                    extra={
                        "week_start": weekly.week_start.isoformat(),
                        "days_studied": weekly.days_studied,
                        "goal_days": weekly.goal_days,
                        "minutes": weekly.minutes,
                        "reviews": weekly.reviews,
                    },
                )

    if state.last_study_date == today:
        return None
    due = await _due_count(db, user_id, now)
    missed_days = (
        0 if state.last_study_date is None else max(0, (today - state.last_study_date).days - 1)
    )
    comeback = prefs.comeback_enabled and missed_days >= settings.learning_comeback_after_days
    if due == 0 and not comeback:
        return None
    kind = "comeback" if comeback else "study_reminder"
    dedupe_key = f"{kind}:{today.isoformat()}"
    if await _already_sent(db, user_id, dedupe_key):
        return None
    return ReminderPlan(
        kind=kind, due=due, streak=state.current, missed_days=missed_days, dedupe_key=dedupe_key
    )


async def send_reminder(
    db: AsyncSession, user_id: uuid.UUID, plan: ReminderPlan, *, now: datetime | None = None
) -> NotificationLog:
    now = now or datetime.now(UTC)
    data: dict[str, object] = {
        "due": plan.due,
        "streak": plan.streak,
        "missed_days": plan.missed_days,
        **plan.extra,
    }
    log = NotificationLog(
        user_id=user_id,
        kind=plan.kind,
        dedupe_key=plan.dedupe_key,
        sent_at=now,
        data=data,
    )
    db.add(log)
    await db.flush()
    await bus.emit(
        db,
        user_id=user_id,
        type="learning.reminder",
        payload={"notification_id": str(log.id), "kind": plan.kind, **data},
    )
    return log


async def run_due_reminders(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    now: datetime | None = None,
) -> int:
    """One worker pass over every owner: send the nudge that is due (at most one each)."""
    from app.models import User

    now = now or datetime.now(UTC)
    async with sessionmaker() as db:
        users = list((await db.execute(select(User.id))).scalars())
    sent = 0
    for user_id in users:
        async with sessionmaker() as db:
            plan = await decide_reminder(db, user_id, settings, now=now)
            if plan is None:
                await db.rollback()
                continue
            await send_reminder(db, user_id, plan, now=now)
            await bus.commit(db)
            sent += 1
    if sent:
        logger.info("study_reminders_sent", extra={"count": sent})
    return sent
