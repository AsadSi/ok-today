# Decisions

Choices made where the spec left room. Newest last.

## Phase 0 (16 Dec 2026)
- **Docker on the Mac is Colima** (none was installed). Free, no Docker Desktop account.
- **`docker-compose.yml` is dev only** (Postgres 17 + backend, `DEBUG=1`). The production compose file comes in phase 4.
- **No Django admin, auth or sessions apps.** Accounts are device keys and the spec has no admin screen.
- **`/api/v1/health` runs `SELECT 1`**, so it fails when Postgres is down.
- **`test:crypto` is added in phase 3** with the crypto code; there is nothing to test before that.
