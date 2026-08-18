"""Static checks for the credential-free, read-only Managed MCP template."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "infra" / "cockroachdb" / "mcp-codex.toml.example"


def test_managed_mcp_template_uses_official_https_endpoint_and_cluster_scope():
    content = TEMPLATE.read_text(encoding="utf-8")
    assert 'url = "https://cockroachlabs.cloud/mcp"' in content
    assert '"mcp-cluster-id"' in content


def test_managed_mcp_template_contains_no_credentials_or_write_configuration():
    content = TEMPLATE.read_text(encoding="utf-8").lower()
    forbidden = ("authorization", "bearer", "api_key", "password", "secret", "database_url")
    assert not any(value in content for value in forbidden)
    assert "read access only" in content
