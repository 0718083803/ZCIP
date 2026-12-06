# ZCIP backend

The backend is a FastAPI application using SQLAlchemy, Pydantic, and SQLite by default.

## Local development

From the repository root:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item .env.example .env
$env:DATABASE_URL = "sqlite:///./zcip_developer.db"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

The application creates tables on startup. If the geography table is empty, it imports from the root `zwe_admin_boundaries.xlsx` workbook. If there are no community problems, it seeds three records marked as synthetic demo data.

To run the tests:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

Tests use isolated temporary SQLite databases. Do not point test runs at a local data database.

## Implemented API areas

- Problems: submission, detail, search/filter/list, status, interests, and proposals.
- Geography: province, district, and ward lookup.
- Clusters: public discovery/detail and administrative review, membership, separation, and merge.
- Dashboard: database-derived counts and distributions with demo data separated.
- Health/OpenAPI: `/health`, `/openapi.json`, and `/docs`.

The clustering service uses baseline token/category similarity. It does not provide semantic understanding and requires human review.

## Configuration and security

See the root `.env.example`. The default database is local SQLite; `DATABASE_URL` can override it.

- `APP_ENV=production` with no `ADMIN_API_KEY` causes protected administrative operations to fail with 503.
- Set a strong `ADMIN_API_KEY` outside source control for production. The application currently uses a shared key, not individual accounts or role-based authentication.
- Local development may leave `ADMIN_API_KEY` empty.
- CAIMEX integration code exists but no active key is included. Live provider analysis is not enabled by this repository configuration.
- CORS allows `https://zcip.sandebrandon13.workers.dev` and the Vite origins `http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:4173`, and `http://127.0.0.1:4173`. Allowed methods are `GET`, `POST`, and `PATCH`; allowed request headers are `Content-Type` and `X-Admin-Key`. Redeploy the backend for this source configuration to take effect in production.

Do not commit `.env`, databases, database backups, or real submission data. Public deployments require persistent database storage, production CORS configuration, health checks, and backup/restore procedures.
