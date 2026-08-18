"""Checkpoint 8 local-to-Cloud migration. Run only inside the supplied Docker image."""
import asyncio
import csv
import hashlib
import json
import os
import re
import ssl
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg

SOURCE_DSN = os.getenv("RESQNET_SOURCE_DATABASE_URL", "postgresql://root@host.docker.internal:26257/resqnet?sslmode=disable")
TARGET_DSN = os.getenv("RESQNET_CLOUD_ADMIN_DATABASE_URL")
CA_PATH = Path(os.getenv("RESQNET_CLOUD_CA_PATH", "/root/cockroach-cloud-ca.crt"))
BACKUP_PATH = Path(os.getenv("RESQNET_BACKUP_PATH", "/backup/resqnet-pre-cloud-migration-20260818"))


def fail(message: str) -> None:
    print(f"CHECKPOINT 8 — FAILED\n{message}", file=sys.stderr)
    raise RuntimeError(message)


def qi(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def target_url_and_tls():
    if not TARGET_DSN:
        fail("RESQNET_CLOUD_ADMIN_DATABASE_URL is required.")
    base = TARGET_DSN.replace("cockroachdb+asyncpg://", "postgresql://").replace("postgresql+asyncpg://", "postgresql://")
    parts = urlsplit(base)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in {"sslmode", "sslrootcert"}]
    url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    if not CA_PATH.is_file() or CA_PATH.stat().st_size == 0:
        fail("Mounted Cloud CA certificate is unavailable or empty.")
    context = ssl.create_default_context(cafile=str(CA_PATH))
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    return url, context


async def tables(conn):
    return [r["table_name"] for r in await conn.fetch("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY table_name")]


async def counts(conn, names):
    return {name: await conn.fetchval(f"SELECT count(*) FROM public.{qi(name)}") for name in names}


async def source_schema(conn, names):
    enums = [dict(r) for r in await conn.fetch("SHOW ENUMS")]
    ddl = {name: await conn.fetchval(f"SELECT create_statement FROM [SHOW CREATE TABLE public.{qi(name)}]") for name in names}
    columns = {name: [r["column_name"] for r in await conn.fetch("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=$1 ORDER BY ordinal_position", name)] for name in names}
    return enums, ddl, columns


def without_vector_indexes(ddl: str) -> tuple[str, list[str]]:
    vector_lines = re.findall(r"\n\tVECTOR INDEX ([^\n]+)", ddl)
    for line in vector_lines:
        ddl = ddl.replace(",\n\tVECTOR INDEX " + line, "")
    return ddl, vector_lines


def vector_index_sql(table: str, definition: str) -> str:
    """Turn SHOW CREATE's inline VECTOR INDEX definition into standalone DDL."""
    match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*) \(([^()]+)\)", definition)
    if not match:
        fail(f"Unsupported vector index definition for {table}: {definition}")
    index_name, key_definition = match.groups()
    # SHOW CREATE emits e.g. `idx_memories_embedding (embedding vector_l2_ops)`.
    # The parenthesized key definition is already complete; wrapping it again
    # produced the invalid `((embedding vector_l2_ops))` SQL.
    return f"CREATE VECTOR INDEX {qi(index_name)} ON public.{qi(table)} ({key_definition})"


async def execute_schema(target, enums, ddl):
    for enum in enums:
        values = ", ".join("'" + value.replace("'", "''") + "'" for value in enum["values"])
        await target.execute(f"CREATE TYPE {enum['schema']}.{enum['name']} AS ENUM ({values})")
    vectors = {}
    for name, statement in ddl.items():
        plain, vector_lines = without_vector_indexes(statement)
        await target.execute(plain)
        vectors[name] = vector_lines
    return vectors


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


async def csv_export(conn, table: str, path: Path):
    await conn.copy_from_query(f"SELECT * FROM public.{qi(table)} ORDER BY {qi('id')}", output=str(path), format="csv", header=True)


async def transfer_and_fingerprint(source, target, names, columns, tmp):
    source_hashes, target_hashes = {}, {}
    for name in names:
        source_file, target_file = tmp / f"{name}.source.csv", tmp / f"{name}.target.csv"
        await csv_export(source, name, source_file)
        await target.copy_to_table(name, source=source_file.open("rb"), format="csv", header=True, columns=columns[name])
        await csv_export(target, name, target_file)
        source_hashes[name], target_hashes[name] = sha256(source_file), sha256(target_file)
        if source_hashes[name] != target_hashes[name]:
            fail(f"Row fingerprint mismatch in table {name}.")
    return source_hashes, target_hashes


async def verify(source, target, names, source_counts, ddl, source_vector_count):
    target_counts = await counts(target, names)
    if source_counts != target_counts:
        fail("Source and target row counts differ: " + json.dumps({"source": source_counts, "target": target_counts}))
    for name in names:
        all_ids = await target.fetchval(f"SELECT count(*) FROM public.{qi(name)}")
        unique_ids = await target.fetchval(f"SELECT count(DISTINCT id) FROM public.{qi(name)}")
        if all_ids != unique_ids:
            fail(f"Duplicate IDs found in target table {name}.")
    cloud_ddl = {name: await target.fetchval(f"SELECT create_statement FROM [SHOW CREATE TABLE public.{qi(name)}]") for name in names}
    mismatched = [name for name in names if ddl[name] != cloud_ddl[name]]
    if mismatched:
        fail("Schema DDL mismatch: " + ", ".join(mismatched))
    memory_ddl = cloud_ddl["memories"]
    vector_count = await target.fetchval("SELECT count(*) FROM public.memories WHERE embedding IS NOT NULL")
    if "VECTOR(768)" not in memory_ddl or "idx_memories_embedding" not in memory_ddl or vector_count != source_vector_count:
        fail("Cloud vector definition, vector index, or non-null vector count is incorrect.")
    for name in ("incidents", "reports"):
        fields = {r["column_name"] for r in await target.fetch("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=$1", name)}
        required = {"verification_status", "verification_confidence", "verified_at", "verified_by", "verification_reason", "source_type", "source_url", "reporter_reference"}
        if not required.issubset(fields):
            fail(f"Verification metadata missing from {name}.")
    # Read-only smoke reads equivalent to the application's core read paths.
    for table in ("incidents", "reports", "evidence", "memories"):
        await target.fetch(f"SELECT * FROM public.{qi(table)} LIMIT 1")
    return target_counts


async def main():
    target_url, tls = target_url_and_tls()
    source = await asyncpg.connect(SOURCE_DSN, ssl=False)
    target = await asyncpg.connect(target_url, ssl=tls)
    try:
        source_db = await source.fetchval("SELECT current_database()")
        target_db = await target.fetchval("SELECT current_database()")
        source_names = await tables(source)
        target_names = await tables(target)
        backup_ok = BACKUP_PATH.is_dir() and any(BACKUP_PATH.rglob("BACKUP_MANIFEST"))
        print("PRE-MIGRATION CHECK")
        print(f"Source: {source_db}")
        print(f"Target: {target_db}")
        print(f"Target tables: {len(target_names)}")
        print("Backup available: " + ("yes" if backup_ok else "no"))
        if target_names:
            existing_counts = await counts(target, target_names)
            fail("Target is nonempty or partially initialized; no writes were attempted. Existing target counts: " + json.dumps(existing_counts, sort_keys=True))
        if source_db != "resqnet" or target_db != "resqnet" or not backup_ok:
            fail("Pre-migration checks failed; target must be the empty resqnet database and backup must be mounted.")
        if os.getenv("RESQNET_MIGRATION_APPROVED") != "YES":
            print("Approval gate not set. Read-only preflight complete.")
            return
        source_counts = await counts(source, source_names)
        source_vector_count = await source.fetchval("SELECT count(*) FROM public.memories WHERE embedding IS NOT NULL")
        enums, ddl, columns = await source_schema(source, source_names)
        vectors = await execute_schema(target, enums, ddl)
        with tempfile.TemporaryDirectory(prefix="resqnet-migration-") as directory:
            source_hashes, target_hashes = await transfer_and_fingerprint(source, target, source_names, columns, Path(directory))
        for table, lines in vectors.items():
            for line in lines:
                await target.execute(vector_index_sql(table, line))
        target_counts = await verify(source, target, source_names, source_counts, ddl, source_vector_count)
        print("CHECKPOINT 8 — VERIFIED")
        print("Source table counts: " + json.dumps(source_counts, sort_keys=True))
        print("Cloud table counts: " + json.dumps(target_counts, sort_keys=True))
        print("Schema comparison: match")
        print(f"Vector verification: VECTOR(768), {source_vector_count} non-null embeddings")
        print("Index verification: idx_memories_embedding present")
        print("Row integrity verification: deterministic CSV fingerprints match")
        print("Missing/extra/duplicate rows: none")
        print("Smoke-test result: core Cloud read queries passed")
    finally:
        await source.close()
        await target.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as error:
        if not str(error).startswith("Pre-migration") and not str(error).startswith("Row fingerprint"):
            print(f"CHECKPOINT 8 — FAILED\n{error}", file=sys.stderr)
        sys.exit(1)
