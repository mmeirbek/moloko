"""The server tells the owner when its backups or disk need attention.

Hourly (worker): the same warnings Settings → Backups shows (services/storage.py). A warning
that matters becomes a message from moloko in its chat, and so a push and a Telegram message
(engine.deliver), at most once a day per warning while it lasts. No model call.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.models.event import AgentEvent
from app.models.tooling import PushSubscription
from app.models.user import User
from app.outreach.engine import deliver
from app.push.texts import lang
from app.services.storage import storage_status

REPEAT = timedelta(hours=24)
TEXTS = {
    "ru": {
        "last_backup_failed": "Резервная копия не удалась. Подробности — в «Настройки → "
        "Резервные копии»; проверьте, подключён ли диск с копиями.",
        "backup_too_old": "Резервной копии не было больше {hours} ч. Проверьте «Настройки → "
        "Резервные копии» и сервис backup (docker compose logs backup).",
        "low_disk": "На диске сервера осталось мало места (меньше {percent} %). Освободите место, "
        "иначе перестанут работать копии и задачи.",
    },
    "en": {
        "last_backup_failed": "The backup failed. Details are in Settings → Backups; check that "
        "the backup disk is connected.",
        "backup_too_old": "There has been no backup for more than {hours} h. Check Settings → "
        "Backups and the backup service (docker compose logs backup).",
        "low_disk": "The server's disk is almost full (less than {percent}% free). Free some "
        "space, or backups and tasks will stop working.",
    },
}


async def owner_locale(db: AsyncSession, user_id: uuid.UUID) -> str:
    """The language of the owner's newest device with notifications, else Russian."""
    row = await db.execute(
        select(PushSubscription.locale)
        .where(PushSubscription.user_id == user_id)
        .order_by(PushSubscription.created_at.desc())
        .limit(1)
    )
    return lang(row.scalar_one_or_none() or "ru")


async def _told_recently(db: AsyncSession, user_id: uuid.UUID, kind: str) -> bool:
    row = await db.execute(
        select(AgentEvent.id)
        .where(
            AgentEvent.user_id == user_id,
            AgentEvent.type == "moloko.reached_out",
            AgentEvent.created_at > datetime.now(UTC) - REPEAT,
            AgentEvent.payload["kind"].astext == kind,
        )
        .limit(1)
    )
    return row.first() is not None


async def check_storage(
    sessionmaker: async_sessionmaker[AsyncSession], settings: Settings
) -> list[str]:
    """One check; returns the warnings the owner was told about now."""
    warnings = [w for w in storage_status(settings)["warnings"] if w in TEXTS["en"]]
    if not warnings:
        return []
    async with sessionmaker() as db:
        users = list((await db.execute(select(User.id))).scalars())
    told: list[str] = []
    for user_id in users:
        for warning in warnings:
            kind = f"alert_{warning}"
            async with sessionmaker() as db:
                if await _told_recently(db, user_id, kind):
                    continue
                locale = await owner_locale(db, user_id)
            text = TEXTS[locale][warning].format(
                hours=settings.backup_max_age_hours, percent=f"{settings.disk_warn_free_percent:g}"
            )
            await deliver(sessionmaker, settings, user_id, text, kind=kind, count=False)
            told.append(warning)
    return told
