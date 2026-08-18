"""
ResQNet — Database Engine & Session
Async SQLAlchemy engine for CockroachDB (PostgreSQL-compatible).
"""
from __future__ import annotations

import ssl
from pathlib import Path
from typing import AsyncGenerator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy.dialects import registry
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlmodel import SQLModel

from app.config import settings


# Register a local dialect name so the Cloud and local CockroachDB connections
# retain SQLAlchemy's Cockroach-specific behavior while using asyncpg.
registry.register(
    "resqnet_cockroachdb.asyncpg",
    "app.db.cockroach_asyncpg",
    "ResQNetCockroachDBDialectAsyncpg",
)


def cockroach_asyncpg_dialect_url(database_url: str) -> str:
    """Route ResQNet's CockroachDB connection through its asyncpg dialect."""
    for prefix in ("postgresql+asyncpg://", "cockroachdb+asyncpg://"):
        if database_url.startswith(prefix):
            return "resqnet_cockroachdb+asyncpg://" + database_url[len(prefix):]
    return database_url


def asyncpg_connection_configuration(
    database_url: str, *, cloud_ca_cert_path: str
) -> tuple[str, dict]:
    """Convert libpq TLS URL options into asyncpg-compatible connect args."""
    parts = urlsplit(database_url)
    parameters = parse_qsl(parts.query, keep_blank_values=True)
    tls = {key.lower(): value for key, value in parameters if key.lower() in {"sslmode", "sslrootcert"}}
    clean_query = [(key, value) for key, value in parameters if key.lower() not in {"sslmode", "sslrootcert"}]
    clean_url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(clean_query), parts.fragment))
    connect_args: dict = {"server_settings": {"application_name": "resqnet-backend"}}

    sslmode = tls.get("sslmode")
    if sslmode == "disable":
        connect_args["ssl"] = False
    elif sslmode == "verify-full":
        ca_path = tls.get("sslrootcert") or cloud_ca_cert_path
        if not ca_path or not Path(ca_path).is_file():
            raise RuntimeError(
                "sslmode=verify-full requires a readable CA certificate; "
                "mount it at the configured Cloud CA path or provide sslrootcert"
            )
        context = ssl.create_default_context(cafile=ca_path)
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        connect_args["ssl"] = context
    elif sslmode:
        raise RuntimeError(f"Unsupported sslmode for asyncpg: {sslmode}")

    return clean_url, connect_args


# ── Engine ────────────────────────────────────────────────────────────────────
engine_url, engine_connect_args = asyncpg_connection_configuration(
    settings.database_url,
    cloud_ca_cert_path=settings.cockroach_cloud_ca_cert_path,
)
engine_url = cockroach_asyncpg_dialect_url(engine_url)
engine = create_async_engine(
    engine_url,
    echo=settings.debug,
    future=True,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    connect_args=engine_connect_args if "asyncpg" in engine_url else {},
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
