"""Teacher mode (Sprint 16): topics, review cards (FSRS), reviews."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from sqlalchemy import case, func, select

from app.api.deps import CurrentAuth, DbSession, GatewayDep, SettingsDep
from app.core.errors import NotFound
from app.learning.projects import (
    MilestoneView,
    ProjectBrief,
    ProjectView,
    add_milestone,
    create_project,
    delete_milestone,
    delete_project,
    list_projects,
    log_work,
    set_milestone_done,
    ship_project,
    update_project,
)
from app.learning.retention import (
    TodayData,
    finish_session,
    preferences,
    start_session,
    today_data,
)
from app.learning.service import (
    add_topic,
    due_cards,
    generate_cards,
    review,
    set_teacher_enabled,
    stats,
    teacher_enabled,
)
from app.learning.weekly import (
    PlanView,
    WeekData,
    save_weekly_plan,
    weekly_data,
)
from app.models.learning import LearningTopic, ReviewCard
from app.schemas.learning import (
    CardOut,
    ComebackOut,
    FocusSuggestionOut,
    GoalOut,
    LearningOut,
    LearningSettingsIn,
    MilestoneCreateIn,
    MilestoneDoneIn,
    MilestoneOut,
    ProjectBriefOut,
    ProjectCreateIn,
    ProjectOut,
    ProjectUpdateIn,
    ProjectWorkIn,
    ReminderOut,
    ReviewIn,
    SessionFinish,
    SessionStart,
    StreakOut,
    StudyPreferencesIn,
    StudyPreferencesOut,
    StudySessionOut,
    TodayOut,
    TopicCreate,
    TopicOut,
    TopicUpdate,
    WeekDayOut,
    WeeklyPlanIn,
    WeeklyPlanOut,
    WeekOut,
    WeekStreakOut,
    WeekTopicOut,
)

router = APIRouter(prefix="/learning", tags=["learning"])


async def _overview(db: DbSession, user_id: uuid.UUID, settings: SettingsDep) -> LearningOut:
    s = await stats(db, user_id)
    return LearningOut(
        enabled=await teacher_enabled(db, user_id, settings),
        available=settings.teacher_enabled,
        topics=s.topics,
        due=s.due,
        reviewed_week=s.reviewed_week,
        topics_week=s.topics_week,
    )


def _today_out(data: TodayData) -> TodayOut:
    cards = []
    for card, title in data.cards:
        item = CardOut.model_validate(card)
        item.topic_title = title
        cards.append(item)
    return TodayOut(
        date=data.day,
        due=data.due,
        reviewed_today=data.reviewed_today,
        minutes_today=data.minutes_today,
        next_action=data.next_action,
        streak=StreakOut(
            current=data.current_streak,
            longest=data.longest_streak,
            freezes=data.freezes,
            studied_today=data.studied_today,
            last_study_date=data.last_study_date,
        ),
        goal=GoalOut(
            daily_minutes=data.daily_goal_minutes,
            minutes_today=data.minutes_today,
            weekly_days=data.weekly_goal_days,
            days_studied=data.days_studied_week,
            week=[
                WeekDayOut(date=day.day, studied=day.studied, minutes=day.minutes)
                for day in data.week
            ],
        ),
        week_focus=data.week_focus,
        comeback=ComebackOut(needed=data.next_action == "comeback", missed_days=data.missed_days),
        reminder=ReminderOut(
            enabled=data.preferences.reminders_enabled,
            time=data.preferences.reminder_time,
            timezone=data.preferences.timezone,
            next_at=data.next_reminder_at,
        ),
        session=StudySessionOut.model_validate(data.session) if data.session else None,
        project=_brief_out(data.project) if data.project is not None else None,
        cards=cards,
    )


def _brief_out(brief: ProjectBrief) -> ProjectBriefOut:
    return ProjectBriefOut(
        id=brief.id,
        title=brief.title,
        milestone_id=brief.milestone_id,
        milestone_title=brief.milestone_title,
        milestone_week_start=brief.milestone_week_start,
        overdue=brief.overdue,
        done=brief.done,
        total=brief.total,
        deadline=brief.deadline,
        days_left=brief.days_left,
    )


def _milestone_out(row: MilestoneView) -> MilestoneOut:
    return MilestoneOut(
        id=row.id,
        title=row.title,
        week_start=row.week_start,
        done_at=row.done_at,
        position=row.position,
    )


def _project_out(project: ProjectView) -> ProjectOut:
    return ProjectOut(
        id=project.id,
        title=project.title,
        goal=project.goal,
        status=project.status,
        deadline=project.deadline,
        shipped_at=project.shipped_at,
        last_worked_at=project.last_worked_at,
        created_at=project.created_at,
        milestones=[_milestone_out(row) for row in project.milestones],
        done=project.done,
        total=project.total,
        next_milestone=(
            _milestone_out(project.next_milestone) if project.next_milestone is not None else None
        ),
        focus_milestone=(
            _milestone_out(project.focus_milestone) if project.focus_milestone is not None else None
        ),
        focus_is_overdue=project.focus_is_overdue,
        overdue=project.overdue,
        days_left=project.days_left,
        minutes_week=project.minutes_week,
        minutes_total=project.minutes_total,
        actions_week=project.actions_week,
    )


def _plan_out(plan: PlanView) -> WeeklyPlanOut:
    return WeeklyPlanOut(
        week_start=plan.week_start,
        goal_days=plan.goal_days,
        focus_topic_id=plan.focus_topic_id,
        focus_title=plan.focus_title,
        focus_note=plan.focus_note,
        reviewed_at=plan.reviewed_at,
    )


def _week_out(data: WeekData) -> WeekOut:
    return WeekOut(
        week_start=data.week_start,
        week_end=data.week_end,
        is_current=data.is_current,
        days=[
            WeekDayOut(date=day.day, studied=day.studied, minutes=day.minutes) for day in data.days
        ],
        days_studied=data.days_studied,
        goal_days=data.goal_days,
        goal_met=data.goal_met,
        minutes=data.minutes,
        reviews=data.reviews,
        sessions=data.sessions,
        project_minutes=data.project_minutes,
        project_actions=data.project_actions,
        best_day=data.best_day,
        best_day_minutes=data.best_day_minutes,
        streak=WeekStreakOut(
            current=data.streak_current,
            longest=data.streak_longest,
            freezes=data.streak_freezes,
        ),
        topics=[
            WeekTopicOut(id=topic.id, title=topic.title, reviews=topic.reviews, due=topic.due)
            for topic in data.topics
        ],
        plan=_plan_out(data.plan) if data.plan is not None else None,
        next_plan=_plan_out(data.next_plan) if data.next_plan is not None else None,
        suggestion=(
            FocusSuggestionOut(
                topic_id=data.suggestion.topic_id,
                title=data.suggestion.title,
                reason=data.suggestion.reason,
            )
            if data.suggestion is not None
            else None
        ),
    )


@router.get("", response_model=LearningOut)
async def overview(ctx: CurrentAuth, db: DbSession, settings: SettingsDep) -> LearningOut:
    return await _overview(db, ctx.user.id, settings)


@router.get("/today", response_model=TodayOut, summary="What to do today")
async def today(ctx: CurrentAuth, db: DbSession, settings: SettingsDep) -> TodayOut:
    data = await today_data(db, ctx.user.id, settings)
    await db.commit()
    return _today_out(data)


@router.get("/weekly", response_model=WeekOut, summary="The week's results and the next plan")
async def week(
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    week_start: Annotated[
        date | None,
        Query(description="Any day of the week; its Monday is used (default: this week)"),
    ] = None,
) -> WeekOut:
    data = await weekly_data(db, ctx.user.id, settings, week_start=week_start)
    await db.commit()
    return _week_out(data)


@router.put("/weekly", response_model=WeeklyPlanOut, summary="Review a week and plan the next")
async def review_week(body: WeeklyPlanIn, ctx: CurrentAuth, db: DbSession) -> WeeklyPlanOut:
    plan = await save_weekly_plan(
        db,
        ctx.user.id,
        body.week_start,
        body.goal_days,
        body.focus_topic_id,
        body.focus_note,
    )
    await db.commit()
    return _plan_out(plan)


@router.get("/projects", response_model=list[ProjectOut], summary="Projects and milestones")
async def projects(ctx: CurrentAuth, db: DbSession, settings: SettingsDep) -> list[ProjectOut]:
    rows = await list_projects(db, ctx.user.id, settings)
    await db.commit()
    return [_project_out(row) for row in rows]


@router.post(
    "/projects",
    response_model=ProjectOut,
    status_code=status.HTTP_201_CREATED,
    summary="Start a project",
)
async def new_project(
    body: ProjectCreateIn, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ProjectOut:
    project = await create_project(
        db,
        ctx.user.id,
        settings,
        title=body.title,
        goal=body.goal,
        deadline=body.deadline,
    )
    await db.commit()
    return _project_out(project)


@router.patch("/projects/{project_id}", response_model=ProjectOut, summary="Edit a project")
async def edit_project(
    project_id: uuid.UUID,
    body: ProjectUpdateIn,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> ProjectOut:
    project = await update_project(
        db,
        ctx.user.id,
        settings,
        project_id,
        title=body.title,
        goal=body.goal,
        status=body.status,
        deadline=body.deadline,
        deadline_set="deadline" in body.model_fields_set,
    )
    await db.commit()
    return _project_out(project)


@router.delete(
    "/projects/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a project",
)
async def remove_project(project_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> Response:
    await delete_project(db, ctx.user.id, project_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/projects/{project_id}/milestones",
    response_model=ProjectOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add a milestone",
)
async def new_milestone(
    project_id: uuid.UUID,
    body: MilestoneCreateIn,
    ctx: CurrentAuth,
    db: DbSession,
) -> ProjectOut:
    project = await add_milestone(
        db,
        ctx.user.id,
        project_id,
        title=body.title,
        week_start=body.week_start,
    )
    await db.commit()
    return _project_out(project)


@router.patch(
    "/projects/{project_id}/milestones/{milestone_id}",
    response_model=ProjectOut,
    summary="Mark a milestone done or not",
)
async def edit_milestone(
    project_id: uuid.UUID,
    milestone_id: uuid.UUID,
    body: MilestoneDoneIn,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> ProjectOut:
    project = await set_milestone_done(
        db,
        ctx.user.id,
        settings,
        project_id,
        milestone_id,
        done=body.done,
    )
    await db.commit()
    return _project_out(project)


@router.delete(
    "/projects/{project_id}/milestones/{milestone_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a milestone",
)
async def remove_milestone(
    project_id: uuid.UUID, milestone_id: uuid.UUID, ctx: CurrentAuth, db: DbSession
) -> Response:
    await delete_milestone(db, ctx.user.id, project_id, milestone_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/projects/{project_id}/work",
    response_model=ProjectOut,
    summary="Log time on a project",
)
async def project_work(
    project_id: uuid.UUID,
    body: ProjectWorkIn,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> ProjectOut:
    project = await log_work(db, ctx.user.id, settings, project_id, minutes=body.minutes)
    await db.commit()
    return _project_out(project)


@router.post(
    "/projects/{project_id}/ship",
    response_model=ProjectOut,
    summary="Ship a project",
)
async def ship(
    project_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ProjectOut:
    project = await ship_project(db, ctx.user.id, settings, project_id)
    await db.commit()
    return _project_out(project)


@router.get("/preferences", response_model=StudyPreferencesOut)
async def get_preferences(ctx: CurrentAuth, db: DbSession) -> StudyPreferencesOut:
    prefs = await preferences(db, ctx.user.id)
    await db.commit()
    return StudyPreferencesOut.model_validate(prefs)


@router.put("/preferences", response_model=StudyPreferencesOut)
async def put_preferences(
    body: StudyPreferencesIn, ctx: CurrentAuth, db: DbSession
) -> StudyPreferencesOut:
    prefs = await preferences(db, ctx.user.id, lock=True)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(prefs, field, value)
    await db.commit()
    await db.refresh(prefs)
    return StudyPreferencesOut.model_validate(prefs)


@router.post("/sessions", response_model=StudySessionOut, status_code=status.HTTP_201_CREATED)
async def begin_session(body: SessionStart, ctx: CurrentAuth, db: DbSession) -> StudySessionOut:
    session = await start_session(db, ctx.user.id, body.kind)
    await db.commit()
    await db.refresh(session)
    return StudySessionOut.model_validate(session)


@router.post("/sessions/{session_id}/finish", response_model=StudySessionOut)
async def end_session(
    session_id: uuid.UUID,
    body: SessionFinish,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> StudySessionOut:
    session = await finish_session(db, ctx.user.id, session_id, settings, minutes=body.minutes)
    await db.commit()
    await db.refresh(session)
    return StudySessionOut.model_validate(session)


@router.put("/settings", response_model=LearningOut)
async def put_settings(
    body: LearningSettingsIn, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> LearningOut:
    await set_teacher_enabled(db, ctx.user.id, body.enabled)
    await db.commit()
    return await _overview(db, ctx.user.id, settings)


@router.get("/topics", response_model=list[TopicOut])
async def list_topics(
    ctx: CurrentAuth,
    db: DbSession,
    archived: bool = Query(False, description="Archived topics instead of active ones"),
) -> list[TopicOut]:
    now = func.now()
    rows = await db.execute(
        select(
            LearningTopic,
            func.count(ReviewCard.id),
            func.coalesce(func.sum(case((ReviewCard.due <= now, 1), else_=0)), 0),
        )
        .outerjoin(ReviewCard, ReviewCard.topic_id == LearningTopic.id)
        .where(
            LearningTopic.user_id == ctx.user.id,
            LearningTopic.status == ("archived" if archived else "active"),
        )
        .group_by(LearningTopic.id)
        .order_by(LearningTopic.created_at.desc())
    )
    out = []
    for topic, cards, due in rows.all():
        item = TopicOut.model_validate(topic)
        item.cards, item.due = int(cards), int(due)
        out.append(item)
    return out


@router.post("/topics", response_model=TopicOut, status_code=status.HTTP_201_CREATED)
async def create_topic(
    body: TopicCreate,
    request: Request,
    ctx: CurrentAuth,
    db: DbSession,
    gateway: GatewayDep,
    settings: SettingsDep,
) -> TopicOut:
    topic = await add_topic(db, ctx.user.id, body.title, notes=body.notes, source="manual")
    if topic is None:
        existing = (
            await db.execute(
                select(LearningTopic).where(
                    LearningTopic.user_id == ctx.user.id,
                    LearningTopic.status == "active",
                    func.lower(LearningTopic.title) == " ".join(body.title.split()).lower(),
                )
            )
        ).scalar_one()
        return TopicOut.model_validate(existing)
    await db.commit()
    target = await gateway.resolve(db, ctx.user.id, None)
    count = await generate_cards(
        request.app.state.db.sessionmaker, gateway, settings, topic.id, target, body.notes
    )
    out = TopicOut.model_validate(topic)
    out.cards = out.due = count
    return out


@router.patch("/topics/{topic_id}", response_model=TopicOut)
async def update_topic(
    topic_id: uuid.UUID, body: TopicUpdate, ctx: CurrentAuth, db: DbSession
) -> TopicOut:
    topic = await db.get(LearningTopic, topic_id)
    if topic is None or topic.user_id != ctx.user.id:
        raise NotFound("Topic not found.")
    if body.title is not None:
        topic.title = " ".join(body.title.split())
    if body.notes is not None:
        topic.notes = body.notes.strip()
    if body.status is not None:
        topic.status = body.status
    await db.commit()
    await db.refresh(topic)
    return TopicOut.model_validate(topic)


@router.delete("/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_topic(topic_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> Response:
    topic = await db.get(LearningTopic, topic_id)
    if topic is None or topic.user_id != ctx.user.id:
        raise NotFound("Topic not found.")
    await db.delete(topic)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/topics/{topic_id}/cards", response_model=list[CardOut])
async def topic_cards(topic_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> list[CardOut]:
    rows = await db.execute(
        select(ReviewCard)
        .where(ReviewCard.topic_id == topic_id, ReviewCard.user_id == ctx.user.id)
        .order_by(ReviewCard.created_at)
    )
    return [CardOut.model_validate(c) for c in rows.scalars()]


@router.get("/due", response_model=list[CardOut], summary="Cards to review now")
async def due(
    ctx: CurrentAuth, db: DbSession, limit: int = Query(20, ge=1, le=100)
) -> list[CardOut]:
    out = []
    for card, title in await due_cards(db, ctx.user.id, limit=limit):
        item = CardOut.model_validate(card)
        item.topic_title = title
        out.append(item)
    return out


@router.post("/cards/{card_id}/review", response_model=CardOut)
async def review_card(
    card_id: uuid.UUID, body: ReviewIn, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> CardOut:
    card = await review(db, ctx.user.id, card_id, body.rating, settings)
    await db.commit()
    await db.refresh(card)
    return CardOut.model_validate(card)
