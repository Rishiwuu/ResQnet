"""One-shot migration: add verification_status column to incidents and reports tables."""
import asyncio
import sys
sys.path.insert(0, ".")

from app.db.engine import engine
from sqlalchemy import text

async def migrate():
    async with engine.begin() as conn:
        try:
            await conn.execute(text(
                "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS verification_status VARCHAR DEFAULT 'unverified'"
            ))
            print("OK: Added verification_status to incidents")
        except Exception as e:
            print(f"incidents: {e}")

        try:
            await conn.execute(text(
                "ALTER TABLE reports ADD COLUMN IF NOT EXISTS verification_status VARCHAR DEFAULT 'unverified'"
            ))
            print("OK: Added verification_status to reports")
        except Exception as e:
            print(f"reports: {e}")

    print("Migration complete.")

asyncio.run(migrate())
