"""Teacher mode (Sprint 16): topics, review cards (FSRS), reviews."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request, Response, status
from sqlalchemy import case, func, select

from app.api.deps import CurrentAuth, DbSession, GatewayDep, SettingsDep
from app.core.errors import NotFound
from app.learning.service import (
    add_topic,
    due_cards,
    generate_cards,
    review,
    set_teacher_enabled,
    stats,
    teacher_enabled,
)
from app.models.learning import LearningTopic, ReviewCard
from app.schemas.learning import (
    CardOut,
    LearningOut,
    LearningSettingsIn,
    ReviewIn,
    TopicCreate,
    TopicOut,
    TopicUpdate,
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


@router.get("", response_model=LearningOut)
async def overview(ctx: CurrentAuth, db: DbSession, settings: SettingsDep) -> LearningOut:
    return await _overview(db, ctx.user.id, settings)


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
