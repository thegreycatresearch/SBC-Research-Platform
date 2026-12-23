"""Async engine and session management."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from sbc.core.config import Settings, get_settings
from sbc.core.exceptions import DatabaseUnavailableError


def create_engine(settings: Settings | None = None, url: str | None = None) -> AsyncEngine:
    settings = settings or get_settings()
    return create_async_engine(
        url or settings.sqlalchemy_database_url,
        echo=settings.db_echo,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


class Database:
    """Holds the engine and session factory for one application instance."""

    def __init__(self, settings: Settings | None = None, url: str | None = None) -> None:
        self.settings = settings or get_settings()
        self.engine = create_engine(self.settings, url=url)
        self.session_factory = create_session_factory(self.engine)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def ping(self) -> dict[str, str]:
        """Check connectivity and report server/PostGIS versions."""
        try:
            async with self.engine.connect() as conn:
                row = (
                    await conn.execute(
                        text(
                            "SELECT version() AS pg, "
                            "(SELECT extversion FROM pg_extension WHERE extname = 'postgis') "
                            "AS postgis"
                        )
                    )
                ).one()
        except Exception as exc:  # pragma: no cover - exercised via health tests
            raise DatabaseUnavailableError(str(exc)) from exc
        return {"postgresql": row.pg.split(" on ")[0], "postgis": row.postgis or "missing"}

    async def dispose(self) -> None:
        await self.engine.dispose()
