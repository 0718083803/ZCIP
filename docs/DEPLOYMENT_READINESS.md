# ZCIP Deployment Readiness

## Current state

- Frontend and backend endpoints are known in existing project documentation.
- CORS uses explicit production and localhost origins.
- `/health` performs a database query and returns HTTP 503 on failure.
- Frontend API origin is public environment configuration.
- SQLite is the default database.

## Persistence blockers

Repository evidence does not establish whether the live Render service has persistent disk or a managed database. SQLite must not be assumed to survive redeployment or restart on ephemeral storage.

## Required environment configuration

- `DATABASE_URL`: persistent database URL or stable SQLite mount.
- `APP_ENV=production` for production authentication behavior.
- `ADMIN_API_KEY`: strong shared administrative key.
- `CAIMEX_API_KEY`, `CAIMEX_BASE_URL` and `CAIMEX_MODEL`: backend-only provider configuration.
- `VITE_API_BASE_URL`: public backend origin in frontend build configuration.

## Migration procedure

1. Back up existing data.
2. Test migration on a database copy.
3. Verify `PRAGMA foreign_key_check`.
4. Preserve three demo records and all genuine submissions.
5. Perform staging deployment before public migration.

## No-go items

- No live deployment was performed.
- No production database or configuration was changed.
- Live Render persistence remains unverified.
- No genuine provider verification was claimed.
