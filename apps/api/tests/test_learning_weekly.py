"""Sprint 20: the weekly loop — the week's numbers in the owner's time zone, the plan for
the next week, and the one weekly nudge that replaces the daily one."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.errors import NotFound
from app.learning.retention import (
    decide_reminder,
    preferences,
    record_event,
    send_reminder,
    today_data,
)
from app.learning.weekly import save_weekly_plan, weekly_data, weekly_due
from app.models import User
from app.models.learning import LearningEvent, LearningTopic, NotificationLog, WeeklyPlan
from tests.conftest import AppFactory, csrf_headers, logged_in_client
from tests.test_chat_memory import make_owner
from tests.test_learning_retention import topic_with_card

# Tuesday 1 December 2026: the current week is Monday 30 November - Sunday 6 December.
NOW = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)  # Wednesday
WEEK = date(2026, 11, 30)
PREVIOUS_WEEK = date(2026, 11, 23)
NEXT_WEEK = date(2026, 12, 7)
SUNDAY = datetime(2026, 12, 6, 17, 0, tzinfo=UTC)


async def test_week_numbers_come_from_events_and_stay_in_the_week(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    card = await topic_with_card(app, user)

    async with app.state.db.sessionmaker() as db:
        await record_event(
            db, user.id, "review", app.state.settings, ref_id=card.id, now=NOW - timedelta(days=2)
        )
        await record_event(
            db,
            user.id,
            "session",
            app.state.settings,
            minutes=5,
            now=NOW - timedelta(hours=1),
            data={"session_kind": "review"},
        )
        # The Sunday before this week: history, not this week's result.
        await record_event(
            db, user.id, "review", app.state.settings, ref_id=card.id, now=NOW - timedelta(days=4)
        )
        await db.commit()

        week = await weekly_data(db, user.id, app.state.settings, now=NOW)
        assert week.week_start == WEEK and week.week_end == date(2026, 12, 6)
        assert week.days_studied == 2 and [day.studied for day in week.days].count(True) == 2
        assert week.minutes == 6  # review = 1 minute, session = 5
        assert week.reviews == 1 and week.sessions == 1
        assert week.goal_days == 4 and week.goal_met is False
        assert week.best_day == date(2026, 12, 2) and week.best_day_minutes == 5
        assert [(topic.title, topic.reviews) for topic in week.topics] == [("SQL joins", 1)]
        assert week.suggestion is not None and week.suggestion.reason == "due"
        assert week.plan is None and week.next_plan is None


async def test_a_plan_sets_the_goal_and_focus_of_its_week(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    card = await topic_with_card(app, user)

    async with app.state.db.sessionmaker() as db:
        # A late review on Monday: the previous week's plan applies to the current one.
        plan = await save_weekly_plan(
            db, user.id, PREVIOUS_WEEK, 2, card.topic_id, "  joins and indexes  ", now=NOW
        )
        await db.commit()
        assert plan.week_start == WEEK and plan.focus_title == "SQL joins"
        assert plan.focus_note == "joins and indexes"

        week = await weekly_data(db, user.id, app.state.settings, now=NOW)
        assert week.goal_days == 2 and week.goal_met is False
        assert week.plan is not None and week.plan.focus_title == "SQL joins"

        today = await today_data(db, user.id, app.state.settings, now=NOW)
        assert today.weekly_goal_days == 2 and today.week_focus == "SQL joins"
        await db.commit()


async def test_reviewing_a_week_writes_the_next_week_plan_via_api(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    card = await topic_with_card(app, user)
    # The API uses the real clock, so the test derives the weeks the same way.
    today = datetime.now(UTC).date()
    week = today - timedelta(days=today.weekday())
    previous = week - timedelta(days=7)
    next_week = week + timedelta(days=7)
    async with logged_in_client(app) as client:
        resp = await client.put(
            "/api/v1/learning/weekly",
            json={
                "week_start": week.isoformat(),
                "goal_days": 5,
                "focus_topic_id": str(card.topic_id),
                "focus_note": " joins ",
            },
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text
        plan = resp.json()
        assert plan["week_start"] == next_week.isoformat()
        assert plan["goal_days"] == 5 and plan["focus_title"] == "SQL joins"
        assert plan["focus_note"] == "joins"

        current = (await client.get("/api/v1/learning/weekly")).json()
        assert current["week_start"] == week.isoformat()
        assert current["next_plan"]["week_start"] == next_week.isoformat()
        assert current["next_plan"]["goal_days"] == 5

        # A late review on Monday may still plan the current week.
        late = await client.put(
            "/api/v1/learning/weekly",
            json={
                "week_start": previous.isoformat(),
                "goal_days": 2,
                "focus_topic_id": str(card.topic_id),
            },
            headers=await csrf_headers(client),
        )
        assert late.status_code == 200 and late.json()["week_start"] == week.isoformat()

        today_data_out = (await client.get("/api/v1/learning/today")).json()
        assert today_data_out["goal"]["weekly_days"] == 2
        assert today_data_out["week_focus"] == "SQL joins"

        # Older weeks are history: the review cannot rewrite them.
        old = await client.put(
            "/api/v1/learning/weekly",
            json={"week_start": (week - timedelta(days=14)).isoformat(), "goal_days": 3},
            headers=await csrf_headers(client),
        )
        assert old.status_code == 409
        bad = await client.put(
            "/api/v1/learning/weekly",
            json={"week_start": week.isoformat(), "goal_days": 8},
            headers=await csrf_headers(client),
        )
        assert bad.status_code == 422
        missing = await client.put(
            "/api/v1/learning/weekly",
            json={
                "week_start": week.isoformat(),
                "goal_days": 3,
                "focus_topic_id": str(uuid.uuid4()),
            },
            headers=await csrf_headers(client),
        )
        assert missing.status_code == 404


async def test_the_weekly_nudge_replaces_the_daily_one_on_its_day(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    await topic_with_card(app, user)
    async with app.state.db.sessionmaker() as db:
        prefs = await preferences(db, user.id)
        prefs.reminder_time = "08:00"
        await db.commit()
        # Studied this morning: the daily nudge is silent, the weekly review is not.
        await record_event(
            db,
            user.id,
            "review",
            app.state.settings,
            now=datetime(2026, 12, 6, 7, 0, tzinfo=UTC),
        )
        await db.commit()

        before_time = await decide_reminder(
            db, user.id, app.state.settings, now=datetime(2026, 12, 6, 7, 30, tzinfo=UTC)
        )
        assert before_time is None
        plan = await decide_reminder(db, user.id, app.state.settings, now=SUNDAY)
        assert plan is not None and plan.kind == "weekly_review"
        assert plan.extra["week_start"] == WEEK.isoformat()
        assert plan.extra["days_studied"] == 1 and plan.extra["reviews"] == 1
        await send_reminder(db, user.id, plan, now=SUNDAY)
        await db.commit()
        assert await decide_reminder(db, user.id, app.state.settings, now=SUNDAY) is None

        log = (await db.execute(select(NotificationLog))).scalar_one()
        assert log.kind == "weekly_review" and log.data["week_start"] == WEEK.isoformat()

        # Saving the review silences the nudge for this week and marks it acted.
        await save_weekly_plan(db, user.id, WEEK, 4, None, "", now=SUNDAY)
        await db.commit()
        await db.refresh(log)
        assert log.acted_at is not None
        assert await weekly_due(db, user.id, prefs, SUNDAY) is None


async def test_no_activity_means_no_weekly_review(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    await topic_with_card(app, user)
    async with app.state.db.sessionmaker() as db:
        prefs = await preferences(db, user.id)
        prefs.reminder_time = "08:00"
        await db.commit()
        assert await weekly_due(db, user.id, prefs, SUNDAY) is None
        plan = await decide_reminder(db, user.id, app.state.settings, now=SUNDAY)
        assert plan is not None and plan.kind == "study_reminder"


async def test_week_boundaries_follow_the_owner_time_zone(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    card = await topic_with_card(app, user)
    # 03:30 Monday in Moscow: the new week has just started there, while UTC is still Sunday.
    now = datetime(2026, 12, 7, 0, 30, tzinfo=UTC)
    async with app.state.db.sessionmaker() as db:
        prefs = await preferences(db, user.id)
        prefs.timezone = "Europe/Moscow"
        await db.commit()
        # 23:30 Sunday Moscow -> the previous week.
        await record_event(
            db,
            user.id,
            "review",
            app.state.settings,
            ref_id=card.id,
            now=datetime(2026, 12, 6, 20, 30, tzinfo=UTC),
        )
        # 01:00 Monday Moscow -> the current week.
        await record_event(
            db,
            user.id,
            "review",
            app.state.settings,
            ref_id=card.id,
            now=datetime(2026, 12, 6, 22, 0, tzinfo=UTC),
        )
        await db.commit()

        previous = await weekly_data(db, user.id, app.state.settings, week_start=WEEK, now=now)
        current = await weekly_data(
            db, user.id, app.state.settings, week_start=date(2026, 12, 7), now=now
        )
        assert previous.days_studied == 1 and previous.minutes == 1
        assert current.days_studied == 1 and current.minutes == 1
        assert current.is_current is True


async def test_weekly_nudge_respects_quiet_hours(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    card = await topic_with_card(app, user)
    async with app.state.db.sessionmaker() as db:
        prefs = await preferences(db, user.id)
        prefs.reminder_time = "08:00"
        prefs.quiet_start, prefs.quiet_end = "09:00", "12:00"
        await db.commit()
        await record_event(
            db,
            user.id,
            "review",
            app.state.settings,
            ref_id=card.id,
            now=datetime(2026, 12, 6, 8, 0, tzinfo=UTC),
        )
        await db.commit()
        quiet = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
        assert await decide_reminder(db, user.id, app.state.settings, now=quiet) is None


async def test_weekly_plan_is_owner_only_and_unique_per_week(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    async with app.state.db.sessionmaker() as db:
        other = User(username="other", password_hash="x")
        db.add(other)
        await db.flush()
        other_topic = LearningTopic(user_id=other.id, title="Not yours", source="manual")
        db.add(other_topic)
        await db.flush()
        with pytest.raises(NotFound):
            await save_weekly_plan(db, user.id, WEEK, 3, other_topic.id, "", now=NOW)

        first = await save_weekly_plan(db, user.id, WEEK, 3, None, "first", now=NOW)
        await db.commit()
        second = await save_weekly_plan(db, user.id, WEEK, 6, None, "second", now=NOW)
        await db.commit()
        assert second.week_start == first.week_start and second.goal_days == 6
        plans = list((await db.execute(select(WeeklyPlan))).scalars())
        assert len(plans) == 1
        assert (await db.execute(select(LearningEvent))).first() is None
