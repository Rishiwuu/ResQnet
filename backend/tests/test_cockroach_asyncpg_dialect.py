import json

import pytest
from sqlalchemy.dialects.postgresql import JSONB

from app.db.cockroach_asyncpg import ResQNetCockroachDBDialectAsyncpg
from app.db.engine import cockroach_asyncpg_dialect_url


class FakeAsyncpgConnection:
    def __init__(self):
        self.codec_calls = []

    async def set_type_codec(self, *args, **kwargs):
        self.codec_calls.append((args, kwargs))


class FakeAdaptedConnection:
    def __init__(self):
        self._connection = FakeAsyncpgConnection()


@pytest.mark.asyncio
async def test_cockroach_dialect_skips_postgresql_json_codec_registration():
    connection = FakeAdaptedConnection()
    dialect = ResQNetCockroachDBDialectAsyncpg()

    await dialect.setup_asyncpg_json_codec(connection)
    await dialect.setup_asyncpg_jsonb_codec(connection)

    assert connection._connection.codec_calls == []


def test_cockroach_engine_uses_the_custom_asyncpg_dialect():
    url = cockroach_asyncpg_dialect_url(
        "postgresql+asyncpg://db.invalid:26257/resqnet"
    )

    assert url.startswith("resqnet_cockroachdb+asyncpg://")


def test_jsonb_bind_and_result_processing_remain_normal_sqlalchemy_values():
    dialect = ResQNetCockroachDBDialectAsyncpg()
    value = {"verification": {"status": "verified"}, "score": 0.98}
    jsonb = JSONB()

    bound = jsonb.bind_processor(dialect)(value)
    returned = jsonb.result_processor(dialect, None)(bound)

    assert isinstance(bound, str)
    assert json.loads(bound) == value
    assert returned == value
