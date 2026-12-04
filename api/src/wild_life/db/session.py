"""Async engine + session factory."""

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from wild_life.config import DB_SCHEMA, settings

# Registers the before_flush audit listener (import for side effect).
from wild_life.db import audit  # noqa: E402

# Registers the before_flush listener that flags locations whose fence moved.
import wild_life.db.geo_dirty  # noqa: E402,F401

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args={"server_settings": {"search_path": f"{DB_SCHEMA},public"}},
)

AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session, committing on success.

    The session carries the credential acting through it, so everything it
    writes — a history row, a moment — is stamped with who did it (S41, S59).
    The principal's own credential has no token id and stamps nothing.
    """
    async with AsyncSessionLocal() as session:
        identity = getattr(request.state, "identity", None)
        if identity is not None:
            session.info[audit.ROLE_KEY] = identity.role
            if identity.token_id is not None:
                session.info[audit.ACTOR_KEY] = identity.token_id
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
