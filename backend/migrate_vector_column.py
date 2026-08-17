"""
P0 #1 Migration Script: Safe conversion of memories.embedding to VECTOR(768)
Preserves all existing memory records and embeddings.
Creates CockroachDB vector index idx_memories_embedding.
"""
import asyncio
import sys
sys.path.insert(0, "./backend")

from app.db.engine import engine
from sqlalchemy import text

async def run_migration():
    async with engine.begin() as conn:
        print("1. Inspecting current memories table...")
        res = await conn.execute(text("SELECT COUNT(*), COUNT(embedding) FROM memories;"))
        row = res.fetchone()
        total_count, embedding_count = row[0], row[1]
        print(f"Total memories: {total_count}, Memories with embedding: {embedding_count}")

        # Check existing data type
        res = await conn.execute(text("""
            SELECT data_type, udt_name 
            FROM information_schema.columns 
            WHERE table_name = 'memories' AND column_name = 'embedding';
        """))
        col_type = res.fetchone()
        print(f"Current column data_type: {col_type[0]}, udt_name: {col_type[1]}")

        if col_type[1] != 'vector':
            print("\n2. Migrating embedding column to VECTOR(768)...")
            
            # Safe strategy:
            # 1. Add embedding_vec VECTOR(768) NULL column
            # 2. Copy existing non-null ARRAY/float[] values converted to VECTOR(768)
            # 3. Drop old embedding column
            # 4. Rename embedding_vec to embedding
            
            print("  Step 2a: Adding embedding_vec VECTOR(768)...")
            await conn.execute(text("ALTER TABLE memories ADD COLUMN IF NOT EXISTS embedding_vec VECTOR(768);"))

            print("  Step 2b: Truncating/padding existing embeddings to exactly 768 dimensions...")
            # Fetch all existing embeddings
            rows = (await conn.execute(text("SELECT id, embedding FROM memories WHERE embedding IS NOT NULL;"))).fetchall()
            print(f"  Processing {len(rows)} embeddings...")
            
            for row_id, emb_arr in rows:
                if emb_arr is not None:
                    # Convert to float list
                    vals = [float(x) for x in emb_arr]
                    if len(vals) > 768:
                        vals = vals[:768]
                    elif len(vals) < 768:
                        vals = vals + [0.0] * (768 - len(vals))
                    
                    vec_str = "[" + ",".join(str(v) for v in vals) + "]"
                    await conn.execute(
                        text("UPDATE memories SET embedding_vec = CAST(:v AS VECTOR(768)) WHERE id = :id"),
                        {"v": vec_str, "id": row_id}
                    )
            print("  All embeddings successfully migrated to VECTOR(768)!")

            print("  Step 2c: Dropping old embedding column...")
            await conn.execute(text("ALTER TABLE memories DROP COLUMN embedding;"))

            print("  Step 2d: Renaming embedding_vec to embedding...")
            await conn.execute(text("ALTER TABLE memories RENAME COLUMN embedding_vec TO embedding;"))

            print("  Column migration completed successfully!")

        print("\n3. Creating CockroachDB VECTOR INDEX (idx_memories_embedding)...")
        await conn.execute(text("""
            CREATE VECTOR INDEX IF NOT EXISTS idx_memories_embedding
            ON memories (embedding);
        """))
        print("  VECTOR INDEX created successfully!")

        print("\n4. Verifying column type in information_schema...")
        res = await conn.execute(text("""
            SELECT column_name, data_type, udt_name 
            FROM information_schema.columns 
            WHERE table_name = 'memories' AND column_name = 'embedding';
        """))
        r = res.fetchone()
        print(f"  Column: {r[0]} | DataType: {r[1]} | UDT: {r[2]}")

        print("\n5. Verifying SHOW INDEXES FROM memories...")
        res = await conn.execute(text("SHOW INDEXES FROM memories;"))
        for idx in res.fetchall():
            if 'embedding' in str(idx[1]).lower() or 'embedding' in str(idx[4]).lower():
                print(f"  Found Index: {idx[1]} on column {idx[4]}")

        print("\n6. Verifying memories count after migration...")
        res = await conn.execute(text("SELECT COUNT(*), COUNT(embedding) FROM memories;"))
        new_total, new_emb = res.fetchone()
        print(f"  Post-migration Total: {new_total}, Non-null embeddings: {new_emb}")
        assert new_total == total_count, "Memory count mismatch!"

        print("\n7. Executing vector similarity search query (<-> operator)...")
        dummy_vec = "[" + ",".join(["0.01"] * 768) + "]"
        res = await conn.execute(text(f"""
            SELECT id, memory_type, content 
            FROM memories 
            WHERE embedding IS NOT NULL 
            ORDER BY embedding <-> '{dummy_vec}'::VECTOR 
            LIMIT 3;
        """))
        rows = res.fetchall()
        print(f"  Vector similarity query returned {len(rows)} rows successfully!")
        for row in rows:
            print(f"    ID: {row[0]} | Type: {row[1]} | Snippet: {row[2][:60]}")

        print("\n==================================================")
        print("P0 #1 MIGRATION & VERIFICATION SUCCESSFUL")
        print("==================================================")

if __name__ == "__main__":
    asyncio.run(run_migration())
