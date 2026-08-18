"""CockroachDB-specific asyncpg dialect behavior for ResQNet."""
from __future__ import annotations

from sqlalchemy_cockroachdb.asyncpg import CockroachDBDialect_asyncpg


class ResQNetCockroachDBDialectAsyncpg(CockroachDBDialect_asyncpg):
    """Avoid PostgreSQL-only binary JSON codec registration in asyncpg.

    CockroachDB's PostgreSQL compatibility layer does not expose
    ``pg_catalog.json`` for asyncpg's codec introspection. SQLAlchemy still
    serializes JSON/JSONB bind values and deserializes result values normally;
    this only prevents its PostgreSQL-specific binary codec registration.
    """

    async def setup_asyncpg_json_codec(self, conn) -> None:
        return None

    async def setup_asyncpg_jsonb_codec(self, conn) -> None:
        return None
