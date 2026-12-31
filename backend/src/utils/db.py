# ── Async SQLAlchemy engine ───────────────────────────────────────────────────
# NullPool avoids event-loop conflicts when background tasks share sessions.
# get_session() = session-per-request pattern for FastAPI endpoints.
# get_async_db_session() = standalone session for Celery/background tasks.

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from src.model import *
from src.model import Base
from src.utils.log import get_logger

from .config import config

logger = get_logger(__name__)

# NullPool: each operation gets a fresh connection.
# Avoids event-loop issues when internal bg tasks share a pooled session across threads
engine = create_async_engine(
    url=config.database_url,
    poolclass=NullPool,
    future=True,
    connect_args={
        "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}",
    },
)


async_session = async_sessionmaker(
    bind=engine, class_=AsyncSession, expire_on_commit=False
)


@asynccontextmanager
# this helps in a way that, each internal async function in the bg task gets a new session, which prevent event loop or connection issue, coupled with the poolclass=NullPool param when creating the engine, it opens a new connection
async def get_async_db_session():
    """
    Get an async database session for use in background tasks.

    Yields:
        AsyncSession: Database session
    """
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            # Re-raised: the error handler or Celery logs it at the right level.
            logger.warning(f"Database session rolled back: {type(e).__name__}: {e}")
            await session.rollback()
            raise
        finally:
            await session.close()


# # Create async session factory
# AsyncSessionLocal = async_sessionmaker(
#     engine, class_=AsyncSession, expire_on_commit=False
# )


# Session-per-request pattern: commit on success, rollback on error, close always
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency function to get database session.

    Yields:
        AsyncSession: Database session
    """
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            # Re-raised: the error handler or Celery logs it at the right level.
            logger.warning(f"Database session rolled back: {type(e).__name__}: {e}")
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """
    Initialize the database by creating all tables defined in the Base metadata.

    This asynchronous function uses the SQLAlchemy engine to create all tables
    that are defined in the Base metadata. It's typically used when setting up
    the database for the first time or after a complete reset.

    The function uses a connection from the engine and runs the create_all
    method synchronously within the asynchronous context.
    """
    try:
        async with engine.begin() as conn:
            # Use run_sync to call the synchronous create_all method in an async context
            await conn.run_sync(Base.metadata.create_all)
    except SQLAlchemyError as e:
        logger.error(f"error creating the db: {e}")


