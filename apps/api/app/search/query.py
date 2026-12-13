"""Search over `search_chunks`: by words (PostgreSQL full text, 'simple' config so Russian
and English both work, then a plain substring match) and, when embeddings exist for the
current model (the local one, else the provider's), also by meaning (pgvector cosine
distance). The two rankings are fused with reciprocal rank fusion, so a result found both
ways comes first. Results are grouped per source (best chunk wins)."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    exists,
    false,
    func,
    literal,
    literal_column,
    or_,
    select,
    text,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.search import WORDS_DOCUMENT, SearchChunk, vector_literal
from app.providers.gateway import ModelGateway
from app.services import ai_services
from app.services.embed import LocalEmbedFailed
from app.services.usage import BudgetExceeded, ModelUnpriced

logger = logging.getLogger("moloko.search")


@dataclass(frozen=True)
class Scope:
    """Which chunks a search may see. The owner sees everything; an agent only its own
    memory (plus shared/project memory it is allowed) and its workspaces' files."""

    types: tuple[str, ...] = ("memory", "file", "attachment")
    memory_filter: ColumnElement[bool] | None = None
    workspace_ids: tuple[uuid.UUID, ...] | None = None  # None = any
    # Work sources (task, agent_message, chat_message): only the work of these agents —
    # tasks they did, messages they sent or received (None = any agent) — and since when.
    work_agent_ids: tuple[uuid.UUID, ...] | None = None
    since: datetime | None = None


WORK_TYPES = ("task", "agent_message", "chat_message")
ALL_TYPES = ("memory", "episode", "file", "attachment", *WORK_TYPES)


@dataclass
class Hit:
    source_type: str
    source_id: uuid.UUID
    title: str
    snippet: str
    score: float
    mode: str
    agent_id: uuid.UUID | None = None
    workspace_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    peer_agent_id: uuid.UUID | None = None
    run_id: uuid.UUID | None = None
    source_at: datetime | None = None
    meta: dict[str, Any] = field(default_factory=dict)


def _where(user_id: uuid.UUID, scope: Scope) -> list[ColumnElement[bool]]:
    parts: list[ColumnElement[bool]] = []
    if "memory" in scope.types:
        cond = SearchChunk.source_type == "memory"
        parts.append(and_(cond, scope.memory_filter) if scope.memory_filter is not None else cond)
    if "file" in scope.types:
        cond = SearchChunk.source_type == "file"
        if scope.workspace_ids is not None:
            cond = and_(cond, SearchChunk.workspace_id.in_(scope.workspace_ids or [uuid.uuid4()]))
        parts.append(cond)
    if "attachment" in scope.types:
        parts.append(SearchChunk.source_type == "attachment")
    if "episode" in scope.types:
        parts.append(SearchChunk.source_type == "episode")
    for kind in WORK_TYPES:
        if kind not in scope.types:
            continue
        clause: ColumnElement[bool] = SearchChunk.source_type == kind
        if scope.work_agent_ids is not None and kind != "chat_message":
            ids = scope.work_agent_ids or (uuid.uuid4(),)
            mine: ColumnElement[bool] = SearchChunk.agent_id.in_(ids)
            if kind == "agent_message":
                mine = or_(mine, SearchChunk.peer_agent_id.in_(ids))
            clause = and_(clause, mine)
        if scope.since is not None:
            clause = and_(clause, SearchChunk.source_at >= scope.since)
        parts.append(clause)
    return [SearchChunk.user_id == user_id, or_(*parts) if parts else false()]


def _snippet(body: str, query: str, size: int = 280) -> str:
    low = body.lower()
    words = [w for w in query.lower().split() if len(w) > 2]
    at = min((low.find(w) for w in words if low.find(w) >= 0), default=0)
    start = max(0, at - size // 3)
    piece = body[start : start + size].strip()
    return ("…" if start > 0 else "") + piece + ("…" if start + size < len(body) else "")


async def search(
    db: AsyncSession,
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    query: str,
    *,
    scope: Scope | None = None,
    limit: int | None = None,
) -> list[Hit]:
    scope = scope or Scope()
    limit = min(limit or settings.search_max_results, 50)
    where = _where(user_id, scope)
    semantic = await _by_meaning(db, gateway, settings, user_id, where, query, limit)
    words = await _by_words(db, where, query, limit)
    return fuse([semantic, words])[:limit] if semantic else words[:limit]


RRF_K = 60  # the usual constant: dampens how much the very top ranks dominate


def fuse(rankings: list[list[Hit]]) -> list[Hit]:
    """Reciprocal rank fusion of several rankings of the same sources. A hit keeps the fields
    (mode, score, snippet) of the ranking where it was found first."""
    scores: dict[tuple[str, uuid.UUID], float] = {}
    first: dict[tuple[str, uuid.UUID], Hit] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking):
            key = (hit.source_type, hit.source_id)
            scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + rank + 1)
            first.setdefault(key, hit)
    return [first[k] for k in sorted(scores, key=lambda k: scores[k], reverse=True)]


def _best_per_source(rows: list[tuple[Hit, float]]) -> list[Hit]:
    hits: dict[tuple[str, uuid.UUID], Hit] = {}
    for hit, score in rows:
        key = (hit.source_type, hit.source_id)
        if key not in hits or hits[key].score < score:
            hits[key] = hit
    return sorted(hits.values(), key=lambda h: h.score, reverse=True)


async def _by_meaning(
    db: AsyncSession,
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    where: list[ColumnElement[bool]],
    query: str,
    limit: int,
) -> list[Hit]:

    engine = await ai_services.embedder(db, gateway, settings, user_id, fallback=True)
    if engine is None:
        return []
    # A query is compared only with chunks embedded by the same model (its tag) …
    has_vectors = (
        await db.execute(select(exists().where(*where, SearchChunk.model == engine.model)))
    ).scalar()
    if not has_vectors:
        return []
    try:
        vectors = await ai_services.embed_texts(db, gateway, settings, user_id, engine, [query])
    except LocalEmbedFailed as exc:  # the local model went away: words still work
        logger.warning("search_query_embed_failed", extra={"error": str(exc)})
        return []
    except (BudgetExceeded, ModelUnpriced) as exc:  # the monthly limit: words still work
        logger.info("search_query_embed_stopped", extra={"error": exc.code})
        return []
    await db.commit()
    query_vector = vectors[0]
    distance = SearchChunk.embedding.op("<=>")(
        text("CAST(:qv AS vector)").bindparams(qv=vector_literal(query_vector))
    )
    rows = (
        await db.execute(
            select(SearchChunk, distance.label("d"))
            .where(
                *where,
                SearchChunk.model == engine.model,
                # … and of the same size (a changed EMBEDDING_DIMENSIONS, a provider that
                # ignores it): pgvector cannot compare vectors of different sizes.
                func.vector_dims(SearchChunk.embedding) == len(query_vector),
            )
            .order_by(distance)
            .limit(limit * 4)
        )
    ).all()
    return _best_per_source(
        [(_hit(chunk, query, 1.0 - float(d), "semantic"), 1.0 - float(d)) for chunk, d in rows]
    )


def full_text_statement(
    where: list[ColumnElement[bool]], query: str, limit: int
) -> Select[tuple[SearchChunk, Any]]:
    tsq = func.plainto_tsquery("simple", query)
    doc: ColumnElement[Any] = literal_column(WORDS_DOCUMENT)  # the indexed expression, verbatim
    rank = func.ts_rank(doc, tsq)
    return (
        select(SearchChunk, rank.label("r"))
        .where(*where, doc.op("@@")(tsq))
        .order_by(rank.desc())
        .limit(limit)
    )


async def _by_words(
    db: AsyncSession, where: list[ColumnElement[bool]], query: str, limit: int
) -> list[Hit]:
    """Full text first, then a plain substring match."""
    rows = (await db.execute(full_text_statement(where, query, limit * 4))).all()
    if not rows:
        like = f"%{query.strip()[:100]}%"
        rows = (
            await db.execute(
                select(SearchChunk, literal(0.1).label("r"))
                .where(*where, or_(SearchChunk.text.ilike(like), SearchChunk.title.ilike(like)))
                .limit(limit * 4)
            )
        ).all()
    return _best_per_source(
        [(_hit(chunk, query, float(r or 0), "words"), float(r or 0)) for chunk, r in rows]
    )


def _hit(chunk: SearchChunk, query: str, score: float, mode: str) -> Hit:
    return Hit(
        source_type=chunk.source_type,
        source_id=chunk.source_id,
        title=chunk.title,
        snippet=_snippet(chunk.text, query),
        score=round(score, 4),
        mode=mode,
        agent_id=chunk.agent_id,
        workspace_id=chunk.workspace_id,
        conversation_id=chunk.conversation_id,
        peer_agent_id=chunk.peer_agent_id,
        run_id=chunk.run_id,
        source_at=chunk.source_at,
        meta=dict(chunk.meta or {}),
    )
