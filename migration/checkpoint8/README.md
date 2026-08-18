# Checkpoint 8 Docker migration runtime

This utility never uses the Windows database client. It connects from a temporary Docker container, using the mounted CA certificate and a private target connection string.

It does not run a migration unless `RESQNET_MIGRATION_APPROVED=YES` is set. Without that flag it performs only source/target/backup preflight checks.

## Build

```powershell
docker build -t resqnet-checkpoint8-migrator .\migration\checkpoint8
```

## Read-only preflight

Set the Cloud connection string in the current PowerShell session; do not put it in this file or commit it.

```powershell
$env:RESQNET_CLOUD_ADMIN_DATABASE_URL = '<private Cloud URL targeting resqnet>'
docker run --rm `
  --add-host=host.docker.internal:host-gateway `
  -e RESQNET_CLOUD_ADMIN_DATABASE_URL `
  -v 'C:\Users\Risha\OneDrive\Desktop\resqnet\cockroach-cloud-ca.crt:/root/cockroach-cloud-ca.crt:ro' `
  -v 'C:\Users\Risha\OneDrive\Desktop\resqnet-backups:/backup:ro' `
  resqnet-checkpoint8-migrator
```

Expected preflight output includes `Source: resqnet`, `Target: resqnet`, `Target tables: 0`, and `Backup available: yes`.

## Approved migration

Only after the preflight output is correct, run:

```powershell
$env:RESQNET_MIGRATION_APPROVED = 'YES'
docker run --rm `
  --add-host=host.docker.internal:host-gateway `
  -e RESQNET_CLOUD_ADMIN_DATABASE_URL `
  -e RESQNET_MIGRATION_APPROVED `
  -v 'C:\Users\Risha\OneDrive\Desktop\resqnet\cockroach-cloud-ca.crt:/root/cockroach-cloud-ca.crt:ro' `
  -v 'C:\Users\Risha\OneDrive\Desktop\resqnet-backups:/backup:ro' `
  resqnet-checkpoint8-migrator
```

The source connection defaults to the local insecure development database at `host.docker.internal:26257/resqnet` and is used only for `SELECT`, metadata queries, and CSV export. The target URL and CA are never logged. The utility refuses a nonempty target and does not alter `defaultdb`, local data, the backup, MCP, or repository configuration.
