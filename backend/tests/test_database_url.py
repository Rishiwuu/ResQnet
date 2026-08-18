from sqlalchemy.engine import make_url
import certifi
import pytest

from app.config import normalize_async_database_url
from app.db.engine import asyncpg_connection_configuration


def test_standard_postgresql_url_uses_asyncpg_without_changing_tls_parameters():
    normalized = normalize_async_database_url(
        "postgresql://db.invalid:26257/resqnet?sslmode=verify-full&sslrootcert=/run/secrets/cockroach-cloud-ca.crt"
    )
    parsed = make_url(normalized)

    assert parsed.drivername == "postgresql+asyncpg"
    assert parsed.database == "resqnet"
    assert parsed.query["sslmode"] == "verify-full"
    assert parsed.query["sslrootcert"] == "/run/secrets/cockroach-cloud-ca.crt"


def test_existing_asyncpg_url_is_unchanged():
    url = "postgresql+asyncpg://root@cockroachdb:26257/resqnet?sslmode=disable"
    assert normalize_async_database_url(url) == url


def test_verify_full_tls_uses_ssl_context_without_libpq_parameters():
    ca_path = certifi.where()
    url = f"postgresql+asyncpg://db.invalid:26257/resqnet?sslmode=verify-full&sslrootcert={ca_path}"

    clean_url, connect_args = asyncpg_connection_configuration(
        url, cloud_ca_cert_path="/unused/default-ca.crt"
    )

    assert "sslmode" not in clean_url
    assert "sslrootcert" not in clean_url
    assert connect_args["ssl"].verify_mode.name == "CERT_REQUIRED"
    assert connect_args["ssl"].check_hostname is True


def test_local_sslmode_disable_is_not_passed_as_asyncpg_keyword():
    clean_url, connect_args = asyncpg_connection_configuration(
        "postgresql+asyncpg://root@localhost:26257/resqnet?sslmode=disable",
        cloud_ca_cert_path="/unused/default-ca.crt",
    )

    assert "sslmode" not in clean_url
    assert connect_args["ssl"] is False


def test_verify_full_uses_the_configured_mounted_ca_when_url_omits_it():
    clean_url, connect_args = asyncpg_connection_configuration(
        "postgresql+asyncpg://db.invalid:26257/resqnet?sslmode=verify-full",
        cloud_ca_cert_path=certifi.where(),
    )

    assert "sslmode" not in clean_url
    assert "sslrootcert" not in clean_url
    assert connect_args["ssl"].verify_mode.name == "CERT_REQUIRED"
    assert connect_args["ssl"].check_hostname is True


def test_verify_full_fails_clearly_when_no_ca_file_is_available(tmp_path):
    missing_ca = tmp_path / "missing-ca.crt"

    with pytest.raises(RuntimeError, match="readable CA certificate"):
        asyncpg_connection_configuration(
            "postgresql+asyncpg://db.invalid:26257/resqnet?sslmode=verify-full",
            cloud_ca_cert_path=str(missing_ca),
        )
