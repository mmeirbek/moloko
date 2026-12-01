"""Sprint 21: the project loop — one real thing to ship, milestones by week, logged work and
shipping that count as learning, and the Today/weekly integration."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.errors import AppError, Conflict, NotFound
from app.learning.projects import (
    add_milestone,
    create_project,
    delete_project,
    list_projects,
    log_work,
    project_brief,
    set_milestone_done,
    ship_project,
    update_project,
)
from app.learning.retention import record_event, streak_state, today_data
from app.learning.weekly import weekly_data
from app.models import User
from app.models.learning import (
    LearningEvent,
    LearningProject,
    ProjectMilestone,
    StudyPreferences,
)
from tests.conftest import AppFactory, csrf_headers, logged_in_client
from tests.test_chat_memory import make_owner
from tests.test_learning_retention import topic_with_card

NOW = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)  # Wednesday
WEEK = date(2026, 11, 30)
LAST_WEEK = date(2026, 11, 23)


async def test_a_project_shows_progress_and_this_weeks_milestone(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    async with app.state.db.sessionmaker() as db:
        project = await create_project(
            db,
            user.id,
            app.state.settings,
            title="  Ship the parser  ",
            goal="Done = a URL in, an AST out",
            deadline=date(2026, 12, 20),
            now=NOW,
        )
        assert project.title == "Ship the parser" and project.status == "active"
        assert project.done == 0 and project.total == 0 and project.days_left == 18

        project = await add_milestone(
            db, user.id, project.id, title="Draft the grammar", week_start=WEEK
        )
        project = await add_milestone(
            db, user.id, project.id, title="Write tests", week_start=date(2026, 12, 8)
        )
        project = await add_milestone(db, user.id, project.id, title="Publish", week_start=None)
        assert project.total == 3 and project.done == 0
        assert project.focus_milestone is not None
        assert project.focus_milestone.title == "Draft the grammar"
        assert project.focus_is_overdue is False and project.overdue == 0
        assert (
            project.next_milestone is not None
            and project.next_milestone.title == "Draft the grammar"
        )

        first = project.milestones[0]
        done = await set_milestone_done(
            db, user.id, app.state.settings, project.id, first.id, done=True, now=NOW
        )
        assert done.done == 1 and done.focus_milestone is None
        event = (await db.execute(select(LearningEvent))).scalar_one()
        assert event.kind == "project" and event.ref_id == project.id
        assert event.data == {"action": "milestone", "milestone_id": str(first.id)}

        # Unticking a step is allowed; the append-only log keeps the fact it was finished once.
        undone = await set_milestone_done(
            db, user.id, app.state.settings, project.id, first.id, done=False, now=NOW
        )
        assert undone.done == 0
        assert len(list((await db.execute(select(LearningEvent))).scalars())) == 1


async def test_work_marks_the_day_and_today_points_at_the_project(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    async with app.state.db.sessionmaker() as db:
        project = await create_project(db, user.id, app.state.settings, title="Ship it")
        project = await add_milestone(db, user.id, project.id, title="Start", week_start=WEEK)
        project = await log_work(db, user.id, app.state.settings, project.id, minutes=5, now=NOW)
        assert project.minutes_week == 5 and project.minutes_total == 5
        assert project.last_worked_at == NOW
        assert project.actions_week == 1

        state = await streak_state(db, user.id, app.state.settings)
        assert state.current == 1 and state.last_study_date == NOW.date()

        today = await today_data(db, user.id, app.state.settings, now=NOW)
        assert today.next_action == "project"
        assert today.project is not None and today.project.milestone_title == "Start"
        assert today.project.done == 0 and today.project.total == 1

        # The daily goal is met: Today says done, but the project still shows its milestone.
        await log_work(db, user.id, app.state.settings, project.id, minutes=15, now=NOW)
        today = await today_data(db, user.id, app.state.settings, now=NOW)
        assert today.next_action == "done" and today.project is not None
        assert today.project.milestone_title == "Start"

        brief = await project_brief(db, user.id, app.state.settings, now=NOW)
        assert brief is not None and brief.id == project.id and brief.overdue is False


async def test_one_active_project_and_a_paused_one_can_wait(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    async with app.state.db.sessionmaker() as db:
        first = await create_project(db, user.id, app.state.settings, title="First")
        with pytest.raises(Conflict):
            await create_project(db, user.id, app.state.settings, title="Second")

        paused = await update_project(db, user.id, app.state.settings, first.id, status="paused")
        assert paused.status == "paused"
        second = await create_project(db, user.id, app.state.settings, title="Second")
        with pytest.raises(Conflict):
            await update_project(db, user.id, app.state.settings, first.id, status="active")

        await update_project(db, user.id, app.state.settings, second.id, status="paused")
        resumed = await update_project(db, user.id, app.state.settings, first.id, status="active")
        assert resumed.status == "active"

        projects = await list_projects(db, user.id, app.state.settings, now=NOW)
        assert [project.title for project in projects] == ["First", "Second"]

        with pytest.raises(AppError):
            await create_project(db, user.id, app.state.settings, title="   ")
        with pytest.raises(AppError):
            await log_work(db, user.id, app.state.settings, first.id, minutes=0)
        with pytest.raises(Conflict):
            await log_work(db, user.id, app.state.settings, second.id, minutes=10)
        with pytest.raises(Conflict):
            await update_project(db, user.id, app.state.settings, first.id, status="shipped")


async def test_overdue_milestones_and_time_zone(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    async with app.state.db.sessionmaker() as db:
        project = await create_project(db, user.id, app.state.settings, title="Ship it")
        project = await add_milestone(
            db, user.id, project.id, title="Was due last week", week_start=LAST_WEEK
        )
        assert project.focus_is_overdue is True and project.overdue == 1
        assert project.focus_milestone is not None
        assert project.focus_milestone.title == "Was due last week"

        today = await today_data(db, user.id, app.state.settings, now=NOW)
        assert today.next_action == "project"
        assert today.project is not None and today.project.overdue is True

        # 23:30 Sunday in Moscow is already Monday there: the work belongs to the new week.
        prefs = (await db.execute(select(StudyPreferences))).scalar_one()
        prefs.timezone = "Europe/Moscow"
        await db.commit()
        sunday = datetime(2026, 12, 6, 20, 30, tzinfo=UTC)  # 23:30 Moscow, Sunday
        await log_work(db, user.id, app.state.settings, project.id, minutes=10, now=sunday)
        monday = datetime(2026, 12, 6, 22, 0, tzinfo=UTC)  # 01:00 Moscow, Monday
        await log_work(db, user.id, app.state.settings, project.id, minutes=20, now=monday)
        this_week = await weekly_data(
            db, user.id, app.state.settings, week_start=date(2026, 12, 7), now=monday
        )
        last_week = await weekly_data(db, user.id, app.state.settings, week_start=WEEK, now=monday)
        assert this_week.project_minutes == 20 and this_week.project_actions == 1
        assert last_week.project_minutes == 10 and last_week.project_actions == 1


async def test_shipping_records_the_event_and_keeps_the_project(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    async with app.state.db.sessionmaker() as db:
        project = await create_project(db, user.id, app.state.settings, title="Ship it")
        project = await add_milestone(
            db, user.id, project.id, title="Make it work", week_start=WEEK
        )
        shipped = await ship_project(db, user.id, app.state.settings, project.id, now=NOW)
        assert shipped.status == "shipped" and shipped.shipped_at == NOW
        event = (await db.execute(select(LearningEvent))).scalar_one()
        assert event.kind == "project" and event.data == {"action": "shipped"}

        # Shipping is idempotent, but nothing else may change afterwards.
        again = await ship_project(db, user.id, app.state.settings, project.id, now=NOW)
        assert again.status == "shipped"
        with pytest.raises(Conflict):
            await add_milestone(db, user.id, project.id, title="Too late")
        with pytest.raises(Conflict):
            await update_project(db, user.id, app.state.settings, project.id, title="Renamed")

        # Deleting the project removes its milestones; the work stays in the learning log.
        await delete_project(db, user.id, project.id)
        assert (await db.execute(select(LearningProject))).first() is None
        assert (await db.execute(select(ProjectMilestone))).first() is None
        assert (await db.execute(select(LearningEvent))).first() is not None


async def test_projects_via_api_and_owner_only(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        created = await client.post(
            "/api/v1/learning/projects",
            json={"title": "Ship the parser", "goal": "A URL in, an AST out"},
            headers=headers,
        )
        assert created.status_code == 201, created.text
        project = created.json()
        assert project["status"] == "active" and project["total"] == 0

        added = await client.post(
            f"/api/v1/learning/projects/{project['id']}/milestones",
            json={"title": "Draft the grammar", "week_start": WEEK.isoformat()},
            headers=await csrf_headers(client),
        )
        assert added.status_code == 201, added.text
        milestone = added.json()["milestones"][0]
        assert milestone["week_start"] == WEEK.isoformat()

        ticked = await client.patch(
            f"/api/v1/learning/projects/{project['id']}/milestones/{milestone['id']}",
            json={"done": True},
            headers=await csrf_headers(client),
        )
        assert ticked.status_code == 200 and ticked.json()["done"] == 1

        worked = await client.post(
            f"/api/v1/learning/projects/{project['id']}/work",
            json={"minutes": 25},
            headers=await csrf_headers(client),
        )
        assert worked.status_code == 200, worked.text
        assert worked.json()["minutes_total"] == 25

        today = (await client.get("/api/v1/learning/today")).json()
        assert today["project"]["id"] == project["id"]

        shipped = await client.post(
            f"/api/v1/learning/projects/{project['id']}/ship",
            headers=await csrf_headers(client),
        )
        assert shipped.status_code == 200 and shipped.json()["status"] == "shipped"
        blocked = await client.patch(
            f"/api/v1/learning/projects/{project['id']}",
            json={"title": "Renamed"},
            headers=await csrf_headers(client),
        )
        assert blocked.status_code == 409

        listed = (await client.get("/api/v1/learning/projects")).json()
        assert len(listed) == 1 and listed[0]["status"] == "shipped"

        removed = await client.delete(
            f"/api/v1/learning/projects/{project['id']}", headers=await csrf_headers(client)
        )
        assert removed.status_code == 204
        assert (await client.get("/api/v1/learning/projects")).json() == []

    # Another owner's project is not visible, even with its id.
    async with app.state.db.sessionmaker() as db:
        other = await create_project(db, user.id, app.state.settings, title="Mine")
        stranger = User(username="stranger", password_hash="x")
        db.add(stranger)
        await db.flush()
        with pytest.raises(NotFound):
            await add_milestone(db, stranger.id, other.id, title="Not yours")
        with pytest.raises(NotFound):
            await log_work(db, stranger.id, app.state.settings, other.id, minutes=5)
        assert await list_projects(db, stranger.id, app.state.settings, now=NOW) == []


async def test_a_week_without_work_has_no_project_minutes(app_factory: AppFactory) -> None:
    app = await app_factory()
    user = await make_owner(app)
    card = await topic_with_card(app, user)
    async with app.state.db.sessionmaker() as db:
        await record_event(
            db, user.id, "review", app.state.settings, ref_id=card.id, now=NOW - timedelta(days=1)
        )
        week = await weekly_data(db, user.id, app.state.settings, now=NOW)
        assert week.project_minutes == 0 and week.project_actions == 0
        assert week.minutes == 1
