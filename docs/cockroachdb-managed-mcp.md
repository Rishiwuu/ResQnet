# CockroachDB Cloud Managed MCP

**Status: IMPLEMENTED — AUTHENTICATION REQUIRED — NOT YET LIVE-VERIFIED.**

ResQNet uses CockroachDB in two complementary ways:

| Capability | Purpose | Access path |
| --- | --- | --- |
| Native `VECTOR(768)` memory | Historical and semantic context | Existing `search_memories` application tool |
| Cloud Managed MCP | Read-only investigation of current structured operations | External Codex MCP connection |

Managed MCP does not replace the FastAPI database connection, vector retrieval, or Gemini's native tool-calling loop. It is intentionally an external operational-investigation source until an authenticated Cloud MCP connection is available.

## Operational scope

Use the MCP connection for current-state questions over tables already present in ResQNet: `incidents`, `reports`, `evidence`, `resources`, `shelters`, `hospitals`, `locations`, `relief_teams`, `aid_requests`, and `decisions`. The `memories` table is available for metadata when useful, but semantic similarity remains the application's `VECTOR(768)` path.

For incidents, preserve `verification_status`, `verification_confidence`, and available source metadata. MCP retrieval never upgrades an `unverified` row to verified truth.

## Read-only Codex configuration

The committed [template](../infra/cockroachdb/mcp-codex.toml.example) is not loaded automatically and contains no credential or token. Copy its content into your personal `~/.codex/config.toml`, replacing only `<cockroachdb-cloud-cluster-id>`:

```toml
[mcp_servers.resqnet-cockroachdb]
url = "https://cockroachlabs.cloud/mcp"
http_headers = { "mcp-cluster-id" = "<cockroachdb-cloud-cluster-id>" }
```

The header limits the connection to one Cloud cluster. Do not add an `Authorization` header, API key, OAuth token, database password, or connection string to this repository or `.env.example`.

## Required manual authentication

1. In CockroachDB Cloud, identify the intended cluster ID from its Overview URL.
2. Add the configuration above to your personal Codex configuration, then restart Codex.
3. Open the MCP connection and complete the browser OAuth flow.
4. Select the intended CockroachDB Cloud organization and **grant read access only**. Do not grant write access.
5. Confirm the connection is scoped to the selected cluster and can list schemas or execute a harmless `SELECT` query.

CockroachDB Cloud controls MCP permissions at authorization time. No OAuth session is available in this repository, so a live identity's read-only permission cannot yet be asserted.

## Read-only verification checklist

After OAuth, run a harmless query such as:

```sql
SELECT id, type, severity, verification_status, verification_confidence
FROM incidents
WHERE status = 'active'
LIMIT 10;
```

Then inspect the Cloud authorization grant and verify that only read access was approved. Do **not** test write access by attempting `INSERT`, `UPDATE`, `DELETE`, DDL, or any other mutation against a live cluster.

## Agent integration and limitations

The current ResQNet Gemini agent has no external-MCP client bridge; it deliberately keeps direct controlled application tools such as `search_memories`, `search_incidents`, `search_resources`, and `retrieve_current_crisis_state`. No unauthenticated MCP proxy or duplicate tool set has been added.

Once the external Codex MCP connection is authenticated, it can investigate live relational state alongside the application agent's vector-memory and verification tools. A runtime Gemini-to-MCP bridge is **not implemented** because it requires an authenticated MCP transport and a new security boundary.

## Reference

Follow the official [CockroachDB Cloud Managed MCP instructions](https://docs.cockroachlabs.com/docs/cockroachcloud/connect-to-the-cockroachdb-cloud-mcp-server) for current client setup and OAuth details.
