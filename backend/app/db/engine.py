"""
ResQNet — Database Engine & Session
Async SQLAlchemy engine for CockroachDB (PostgreSQL-compatible).
"""
from __future__ import annotations

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlmodel import SQLModel

from app.config import settings

# ── Engine ────────────────────────────────────────────────────────────────────
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    future=True,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    connect_args={
        "server_settings": {
            "application_name": "resqnet-backend",
        }
    } if "asyncpg" in settings.database_url else {},
)

# ── Session factory ───────────────────────────────────────────────────────────
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


# ── Dependency ────────────────────────────────────────────────────────────────
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def create_db_and_tables() -> None:
    """Create all tables on startup. In production, use Alembic migrations."""
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


async def init_vector_index() -> None:
    """
    Create the CockroachDB distributed vector index (C-SPANN) on memories.embedding.
    This is idempotent — safe to call on every startup.

    Requires: memories.embedding MUST be VECTOR(n) type (not FLOAT[]).
    CockroachDB 24.3+ vector index DDL syntax:
      CREATE VECTOR INDEX IF NOT EXISTS <name> ON <table> (<vector_column>)

    CockroachDB Capability #1: Distributed Vector Indexing (C-SPANN)
    """
    # CockroachDB 24.3+ syntax — no USING clause, no dimension arg
    vector_index_sql = """
    CREATE VECTOR INDEX IF NOT EXISTS idx_memories_embedding
    ON memories (embedding);
    """
    try:
        async with engine.begin() as conn:
            await conn.exec_driver_sql(vector_index_sql)
        import logging
        logging.getLogger("resqnet").info(
            "VECTOR INDEX idx_memories_embedding created/verified on memories.embedding"
        )
    except Exception as e:
        # May fail on older CockroachDB or if column is not yet VECTOR type
        # Search still works via brute-force <-> cosine distance scan
        import logging
        logging.getLogger("resqnet").warning(
            f"Could not create VECTOR INDEX (will use sequential scan): {e}"
        )
