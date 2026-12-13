"""Async SQLAlchemy engine / session factory.

PostgreSQL is the single durable store (spec invariant 2). Connections are created
lazily, so the API process starts even while PostgreSQL is still booting; the
health endpoint reports the real state.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings

DEFAULT_LIMIT_INFO = "default_monthly_limit_usd"


class Database:
    def __init__(self, settings: Settings) -> None:
        self.engine: AsyncEngine = create_async_engine(
            settings.database_url,
            pool_pre_ping=True,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
        )
        # The default limit reaches the budget check through the session (``db.info``).
        self.sessionmaker: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self.engine,
            expire_on_commit=False,
            info={DEFAULT_LIMIT_INFO: settings.default_monthly_limit_usd},
        )

    async def ping(self) -> None:
        async with self.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    async def dispose(self) -> None:
        await self.engine.dispose()
