"""Safe one-shot migration for trust-aware incident/report fields."""
import asyncio
import sys
sys.path.insert(0, ".")

from app.db.engine import engine
from sqlalchemy import text

async def migrate():
    async with engine.begin() as conn:
        columns = {
            "verification_status": "VARCHAR NOT NULL DEFAULT 'unverified'",
            "verification_confidence": "FLOAT8 NOT NULL DEFAULT 0",
            "verified_at": "TIMESTAMPTZ NULL",
            "verified_by": "VARCHAR NULL",
            "verification_reason": "VARCHAR NULL",
            "source_type": "VARCHAR NOT NULL DEFAULT 'citizen'",
            "source_url": "VARCHAR NULL",
            "reporter_reference": "VARCHAR NULL",
        }
        for table in ("incidents", "reports"):
            for name, definition in columns.items():
                await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {definition}"))
            await conn.execute(text(
                f"CREATE INDEX IF NOT EXISTS idx_{table}_verification_status ON {table} (verification_status)"
            ))
            print(f"OK: verified trust fields on {table}")

    print("Migration complete.")

asyncio.run(migrate())
