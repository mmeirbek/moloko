"""The owner's chess accounts and the periodic import of their games."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.chess import importers
from app.chess.analysis import win_percent
from app.core.config import Settings
from app.core.errors import AppError
from app.events import bus
from app.models.chess import ChessAccount, ChessGame

logger = logging.getLogger("moloko.chess")

SITES = ("lichess", "chesscom")
FRESH = timedelta(hours=24)  # newer games of a first import are analysed at once


class UsernameInvalid(AppError):
    status_code = 422
    code = "chess_username_invalid"
    message = "A username is 2 to 30 letters, digits, '_' or '-'."


async def list_accounts(db: AsyncSession, user_id: uuid.UUID) -> list[ChessAccount]:
    rows = await db.execute(select(ChessAccount).where(ChessAccount.user_id == user_id))
    return sorted(rows.scalars(), key=lambda a: SITES.index(a.site))


async def set_accounts(
    db: AsyncSession, user_id: uuid.UUID, names: dict[str, str | None]
) -> list[ChessAccount]:
    """Set the username per site; empty removes the account (its games stay)."""
    current = {a.site: a for a in await list_accounts(db, user_id)}
    for site, raw in names.items():
        if site not in SITES:
            continue
        name = (raw or "").strip()
        account = current.get(site)
        if not name:
            if account is not None:
                await db.delete(account)
            continue
        if not importers.USERNAME.fullmatch(name):
            raise UsernameInvalid()
        if account is None:
            db.add(ChessAccount(user_id=user_id, site=site, username=name))
        elif account.username.lower() != name.lower():
            account.username = name
            account.synced_until = account.etag = account.last_error = None
            account.last_sync_at = None
        else:
            account.username = name
    await bus.emit(db, user_id=user_id, type="chess.accounts.updated", payload={})
    await bus.commit(db)
    return await list_accounts(db, user_id)


async def request_sync(db: AsyncSession, user_id: uuid.UUID) -> int:
    """Import at the next worker tick (within a minute). Returns the number of accounts."""
    accounts = await list_accounts(db, user_id)
    for account in accounts:
        account.last_sync_at = None
    await db.commit()
    return len(accounts)


def known_evals(raw: list[dict[str, Any]] | None, plies: int | None = None) -> list[dict[str, Any]]:
    """Lichess's own analysis (White's view after each ply) → our per-ply evals."""
    out: list[dict[str, Any]] = []
    for index, item in enumerate(raw or []):
        if not isinstance(item, dict) or ("eval" not in item and "mate" not in item):
            return []
        cp, mate = item.get("eval"), item.get("mate")
        out.append(
            {
                "ply": index + 1,
                "cp": cp,
                "mate": mate,
                "win": round(win_percent(cp, mate), 1),
                "source": "lichess",
            }
        )
    return out if plies is None or len(out) == plies else []


async def store_games(
    db: AsyncSession,
    user_id: uuid.UUID,
    games: list[importers.ImportedGame],
    settings: Settings,
    *,
    first_import: bool,
    now: datetime,
) -> int:
    if not games:
        return 0
    ids = {g.site_game_id for g in games}
    site = games[0].site
    have = set(
        (
            await db.execute(
                select(ChessGame.site_game_id).where(
                    ChessGame.user_id == user_id,
                    ChessGame.site == site,
                    ChessGame.site_game_id.in_(ids),
                )
            )
        ).scalars()
    )
    added = 0
    for g in games:
        if g.site_game_id in have:
            continue
        have.add(g.site_game_id)
        analyse = g.speed in settings.chess_analyse_speeds
        db.add(
            ChessGame(
                user_id=user_id,
                site=g.site,
                site_game_id=g.site_game_id,
                url=g.url,
                played_at=g.played_at,
                my_color=g.my_color,
                white=g.white,
                black=g.black,
                white_rating=g.white_rating,
                black_rating=g.black_rating,
                result=g.result,
                my_result=importers.my_result(g.result, g.my_color),
                speed=g.speed,
                time_control=g.time_control,
                eco=g.eco,
                opening=g.opening,
                pgn=g.pgn,
                analysis_status="queued" if analyse else "skipped",
                priority=0 if first_import and now - g.played_at > FRESH else 1,
                evals=known_evals(g.known_evals) or None,
            )
        )
        added += 1
    return added


async def sync_account(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    account_id: uuid.UUID,
    *,
    now: datetime | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> int:
    """Import one account's new games. Returns how many were added; errors go to last_error."""
    now = now or datetime.now(UTC)
    async with sessionmaker() as db:
        account = await db.get(ChessAccount, account_id)
        if account is None or not account.enabled:
            return 0
        site, username, user_id = account.site, account.username, account.user_id
        first = account.synced_until is None and account.etag is None
        since, etag = account.synced_until, account.etag
    limit = max(1, settings.chess_backfill_games) if first else 300
    error: str | None = None
    batch = importers.Batch(synced_until=since, etag=etag)
    try:
        if site == "lichess":
            batch = await importers.fetch_lichess(
                username,
                base_url=settings.chess_lichess_url,
                since=since,
                max_games=limit,
                transport=transport,
            )
        else:
            batch = await importers.fetch_chesscom(
                username,
                base_url=settings.chess_chesscom_url,
                first_import=first,
                etag=etag,
                max_games=limit,
                transport=transport,
            )
    except importers.RateLimited:
        error = "rate limited; will try again at the next import"
    except importers.SiteError as exc:
        error = str(exc)
    except (httpx2.HTTPError, ValueError):
        error = "the site could not be reached"
    async with sessionmaker() as db:
        account = await db.get(ChessAccount, account_id, with_for_update=True)
        if account is None or account.username != username:
            return 0  # changed or removed meanwhile
        account.last_sync_at = now
        account.last_error = error
        added = 0
        if error is None:
            added = await store_games(
                db, user_id, batch.games, settings, first_import=first, now=now
            )
            account.synced_until = batch.synced_until or account.synced_until
            account.etag = batch.etag
            if site == "chesscom" and account.synced_until is None:
                account.synced_until = now  # first import done (chess.com has no "since")
        await bus.emit(
            db,
            user_id=user_id,
            type="chess.games.imported",
            payload={"site": site, "added": added, "error": error},
        )
        await bus.commit(db)
    if error:
        logger.warning("chess_sync_failed", extra={"site": site, "error": error})
    return added


async def sync_due(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    now: datetime | None = None,
    user_id: uuid.UUID | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> int:
    """Import every enabled account that is due (or all of ``user_id``'s now). One request to
    one site at a time."""
    now = now or datetime.now(UTC)
    due_before = now - timedelta(minutes=settings.chess_sync_minutes)
    async with sessionmaker() as db:
        query = select(ChessAccount.id).where(ChessAccount.enabled.is_(True))
        if user_id is not None:
            query = query.where(ChessAccount.user_id == user_id)
        else:
            query = query.where(
                (ChessAccount.last_sync_at.is_(None)) | (ChessAccount.last_sync_at < due_before)
            )
        ids = list((await db.execute(query.order_by(ChessAccount.created_at))).scalars())
    added = 0
    for account_id in ids:
        added += await sync_account(
            sessionmaker, settings, account_id, now=now, transport=transport
        )
    return added
