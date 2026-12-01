"""Sprint 19: the retention loop — Today, streaks with freezes, focus sessions, preferences,
the one deterministic study nudge a day, comebacks and the back-off after ignored nudges."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from sqlalchemy import select

from app.learning.retention import (
    decide_reminder,
    local_date,
    preferences,
    record_event,
    run_due_reminders,
    send_reminder,
    start_session,
)
from app.learning.service import new_card
from app.models import User
from app.models.event import AgentEvent
from app.models.learning import (
    LearningEvent,
    LearningTopic,
    NotificationLog,
    ReviewCard,
    StreakState,
    StudyPreferences,
)
from tests.conftest import AppFactory, csrf_headers, logged_in_client
from tests.test_chat_memory import make_owner


async def topic_with_card(app: FastAPI, user: User, *, due: datetime | None = None) -> ReviewCard:
    async with app.state.db.sessionmaker() as db:
        topic = LearningTopic(user_id=user.id, title="SQL joins", source="manual")
        db.add(topic)
        await db.flush()
        card = new_card(user.id, topic.id, "LEFT or INNER?", "LEFT keeps unmatched rows.")
        if due is not None:
            card.due = due
        db.add(card)
        await db.commit()
        await db.refresh(card)
        return card


async def test_today_review_and_streak(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    await topic_with_card(app, user)
    async with logged_in_client(app) as client:
        today = (await client.get("/api/v1/learning/today")).json()
        assert today["due"] == 1 and today["next_action"] == "review"
        assert today["streak"]["current"] == 0 and today["streak"]["studied_today"] is False
        assert today["goal"]["daily_minutes"] == 15 and today["goal"]["weekly_days"] == 4
        assert len(today["goal"]["week"]) == 7 and len(today["cards"]) == 1
        assert today["cards"][0]["topic_title"] == "SQL joins"
        assert today["reminder"]["enabled"] is True and today["session"] is None

        card_id = today["cards"][0]["id"]
        resp = await client.post(
            f"/api/v1/learning/cards/{card_id}/review",
            json={"rating": 3},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200

        today = (await client.get("/api/v1/learning/today")).json()
        assert today["due"] == 0 and today["reviewed_today"] == 1
        assert today["streak"]["current"] == 1 and today["streak"]["studied_today"] is True
        assert today["next_action"] == "session"
        assert today["goal"]["days_studied"] == 1
        assert sum(1 for day in today["goal"]["week"] if day["studied"]) == 1

    async with app.state.db.sessionmaker() as db:
        events = list((await db.execute(select(LearningEvent))).scalars())
        assert [e.kind for e in events] == ["review"]
        state = (await db.execute(select(StreakState))).scalar_one()
        assert state.current == 1 and state.longest == 1


async def test_a_missed_day_costs_a_freeze_a_longer_gap_resets(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    async with app.state.db.sessionmaker() as db:
        prefs = await preferences(db, user.id)
        today = local_date(prefs, now)
        db.add(
            StreakState(
                user_id=user.id,
                current=5,
                longest=5,
                last_study_date=today - timedelta(days=2),
                freezes=1,
            )
        )
        await db.commit()
        await record_event(db, user.id, "review", app.state.settings, now=now)
        await db.commit()
        state = (await db.execute(select(StreakState))).scalar_one()
        assert state.current == 6 and state.freezes == 0
        assert state.freeze_used_on == today - timedelta(days=1)

        state.last_study_date = today - timedelta(days=4)
        state.current = 6
        state.freezes = 1
        await db.commit()
        await record_event(db, user.id, "review", app.state.settings, now=now)
        await db.commit()
        state = (await db.execute(select(StreakState))).scalar_one()
        assert state.current == 1 and state.freezes == 1


async def test_reminder_once_a_day_quiet_hours_and_studied_today(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    await topic_with_card(app, user)
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    async with app.state.db.sessionmaker() as db:
        prefs = await preferences(db, user.id)
        prefs.reminder_time = "08:00"
        prefs.quiet_start, prefs.quiet_end = "22:00", "08:00"
        await db.commit()

        plan = await decide_reminder(db, user.id, app.state.settings, now=now)
        assert plan is not None and plan.kind == "study_reminder" and plan.due == 1
        await send_reminder(db, user.id, plan, now=now)
        await db.commit()
        assert await decide_reminder(db, user.id, app.state.settings, now=now) is None

        # Quiet hours (the next day, so the once-a-day dedupe is not what stops it).
        tomorrow = now + timedelta(days=1)
        prefs.quiet_start, prefs.quiet_end = "00:00", "23:59"
        await db.commit()
        assert await decide_reminder(db, user.id, app.state.settings, now=tomorrow) is None

        # Studied today: no nudge.
        prefs.quiet_start, prefs.quiet_end = "22:00", "08:00"
        await db.commit()
        await record_event(db, user.id, "review", app.state.settings, now=tomorrow)
        await db.commit()
        assert await decide_reminder(db, user.id, app.state.settings, now=tomorrow) is None


async def test_two_missed_days_become_a_five_minute_comeback(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    async with app.state.db.sessionmaker() as db:
        prefs = await preferences(db, user.id)
        prefs.reminder_time = "08:00"
        today = local_date(prefs, now)
        db.add(
            StreakState(
                user_id=user.id,
                current=4,
                longest=4,
                last_study_date=today - timedelta(days=3),
                freezes=2,
            )
        )
        await db.commit()
        plan = await decide_reminder(db, user.id, app.state.settings, now=now)
        assert plan is not None and plan.kind == "comeback" and plan.missed_days == 2


async def test_three_ignored_nudges_back_off(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    await topic_with_card(app, user)
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    async with app.state.db.sessionmaker() as db:
        prefs = await preferences(db, user.id)
        prefs.reminder_time = "08:00"
        today = local_date(prefs, now)
        db.add(
            StreakState(
                user_id=user.id,
                current=2,
                longest=2,
                last_study_date=today - timedelta(days=1),
                freezes=2,
            )
        )
        for days in (3, 2, 1):
            db.add(
                NotificationLog(
                    user_id=user.id,
                    kind="study_reminder",
                    dedupe_key=f"study_reminder:{(today - timedelta(days=days)).isoformat()}",
                    sent_at=now - timedelta(days=days),
                )
            )
        await db.commit()
        assert await decide_reminder(db, user.id, app.state.settings, now=now) is None

        # After the back-off window a new nudge is allowed.
        for row in (await db.execute(select(NotificationLog))).scalars():
            row.sent_at = now - timedelta(days=10)
        await db.commit()
        plan = await decide_reminder(db, user.id, app.state.settings, now=now)
        assert plan is not None and plan.kind == "study_reminder"


async def test_worker_sends_one_nudge_and_emits_an_event(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    await topic_with_card(app, user)
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    async with app.state.db.sessionmaker() as db:
        prefs = await preferences(db, user.id)
        prefs.reminder_time = "08:00"
        await db.commit()

    assert await run_due_reminders(app.state.db.sessionmaker, app.state.settings, now=now) == 1
    assert await run_due_reminders(app.state.db.sessionmaker, app.state.settings, now=now) == 0
    async with app.state.db.sessionmaker() as db:
        log = (await db.execute(select(NotificationLog))).scalar_one()
        assert log.kind == "study_reminder" and log.data["due"] == 1
        event = (
            await db.execute(select(AgentEvent).where(AgentEvent.type == "learning.reminder"))
        ).scalar_one()
        assert event.type == "learning.reminder"
        assert event.payload["notification_id"] == str(log.id)
        assert event.payload["kind"] == "study_reminder"


async def test_focus_session_records_minutes(app_factory: AppFactory) -> None:
    app = await app_factory()
    await make_owner(app)
    async with logged_in_client(app) as client:
        started = await client.post(
            "/api/v1/learning/sessions",
            json={"kind": "comeback"},
            headers=await csrf_headers(client),
        )
        assert started.status_code == 201
        session = started.json()
        assert session["completed"] is False and session["kind"] == "comeback"

        today = (await client.get("/api/v1/learning/today")).json()
        assert today["session"]["id"] == session["id"]

        finished = await client.post(
            f"/api/v1/learning/sessions/{session['id']}/finish",
            json={"minutes": 5},
            headers=await csrf_headers(client),
        )
        assert finished.status_code == 200
        assert finished.json()["completed"] is True and finished.json()["minutes"] == 5

        today = (await client.get("/api/v1/learning/today")).json()
        assert today["minutes_today"] == 5 and today["streak"]["current"] == 1
        assert today["session"] is None


async def test_preferences_api(app_factory: AppFactory) -> None:
    app = await app_factory()
    await make_owner(app)
    async with logged_in_client(app) as client:
        resp = await client.put(
            "/api/v1/learning/preferences",
            json={
                "daily_goal_minutes": 20,
                "weekly_goal_days": 5,
                "reminder_time": "19:30",
                "timezone": "Europe/Moscow",
                "reminders_enabled": False,
            },
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text
        prefs = resp.json()
        assert prefs["daily_goal_minutes"] == 20 and prefs["timezone"] == "Europe/Moscow"
        assert prefs["reminders_enabled"] is False

        today = (await client.get("/api/v1/learning/today")).json()
        assert today["goal"]["daily_minutes"] == 20 and today["goal"]["weekly_days"] == 5
        assert today["reminder"]["time"] == "19:30" and today["reminder"]["enabled"] is False

        bad = await client.put(
            "/api/v1/learning/preferences",
            json={"timezone": "Mars/Olympus"},
            headers=await csrf_headers(client),
        )
        assert bad.status_code == 422
        bad = await client.put(
            "/api/v1/learning/preferences",
            json={"reminder_time": "25:00"},
            headers=await csrf_headers(client),
        )
        assert bad.status_code == 422


async def test_sessions_belong_to_their_owner(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        resp = await client.post(
            f"/api/v1/learning/sessions/{uuid.uuid4()}/finish",
            json={},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 404


async def test_session_rounding_and_defaults(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    async with app.state.db.sessionmaker() as db:
        session = await start_session(
            db, user.id, "review", now=datetime.now(UTC) - timedelta(minutes=3)
        )
        await db.commit()
        session_id = session.id
    async with logged_in_client(app) as client:
        resp = await client.post(
            f"/api/v1/learning/sessions/{session_id}/finish",
            json={},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200
        assert resp.json()["minutes"] >= 3

    async with app.state.db.sessionmaker() as db:
        assert (await db.execute(select(StudyPreferences))).scalar_one() is not None
