from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.core.config import get_settings

_settings = get_settings()

# pool_pre_ping guards against stale connections after a managed Postgres
# instance recycles them — cheap insurance at any replica count
# (ARCHITECTURE.md §6 connection pooling).
engine = create_async_engine(_settings.database_url, pool_pre_ping=True, future=True)

async_session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


@asynccontextmanager
async def get_session() -> AsyncIterator[AsyncSession]:
    async with async_session_factory() as session:
        yield session
