# Zimbabwe Community Intelligence Platform (ZCIP)

ZCIP is a community-challenge reporting and discovery platform. It stores original submissions, links them to Zimbabwean administrative geography, provides a baseline similarity-based clustering workflow with human review, and exposes database-derived dashboard metrics.

ZCIP is an active development project, not a production-ready public service. The current local database contains only synthetic demonstration records; it has no genuine submissions or clusters. Do not present demo records as community intelligence.

## Implemented

- FastAPI backend with SQLAlchemy persistence.
- SQLite by default, configurable through `DATABASE_URL`.
- Zimbabwe province, district, and ward import from the included COD-AB workbook.
- Community problem submission, discovery, and detail pages.
- Synthetic demo records explicitly marked in the data and interface.
- Baseline token/category similarity suggestions; these are not semantic analysis and require human review.
- Cluster discovery, details, approval/rejection, membership changes, separation, and merge operations.
- Dashboard counts and distributions with demo data separated from genuine-submission metrics.
- Frontend tests, backend tests, lint, and production build scripts.

## Not currently available or verified

- The backend is configured for the CAIMEX OpenAI-compatible API. The provider model catalog lists `caimex/auto`, but no local API key is configured; genuine completion requests remain unverified.
- No genuine community submissions or cluster intelligence are present in the supplied database.
- No production hosting, database service, account system, role-based access control, or deployment automation is included.
- The development shared-key behavior is not a substitute for production identity/authentication.

## Architecture

- `backend/`: FastAPI routes, Pydantic schemas, SQLAlchemy models, geographic importer, and baseline cluster similarity service.
- `frontend/`: React, TypeScript, Vite, React Router, and responsive CSS.
- `zwe_admin_boundaries.xlsx`: source workbook used to import Zimbabwe administrative geography.
- Root `.env.example`: local environment template. `.env` is ignored and must never be published.

## Requirements

- Python 3.10 or later (use a runtime compatible with the pinned/ranged packages in `backend/requirements.txt`).
- Node.js and npm versions supported by the frontend dependencies.

## AI Challenge Brief

Each community problem detail can present an AI Challenge Brief derived from the persisted
CAIMEX analysis. It summarizes the submitted challenge, labels possible contributing factors
as hypotheses, lists innovation directions, identifies questions for further investigation,
and displays any known limitations. The information is preliminary and must be assessed against
community evidence and human review; it is not a verified fact or guaranteed solution path.

The brief is read from the existing analysis and opportunity records. It does not trigger a
provider request on page load, so unavailable credentials or provider failures leave the original
submission visible with a clear not-analysed or provider-unavailable state.

### Provider configuration and cost

The integration calls CAIMEX at `https://api.caimex.ai/v1/chat/completions`; this is CAIMEX's
service, not OpenRouter. It uses a chat-completions request with JSON response mode. The configured
model is selected independently with backend-only `CAIMEX_MODEL`; the current default `caimex/auto`
is listed by CAIMEX's [`/v1/models` catalog](https://api.caimex.ai/v1/models). Configure the key
only in the root `.env` as `CAIMEX_API_KEY`; it is not exposed to the frontend.

The catalog does not publish pricing for `caimex/auto`, so its operating cost cannot be estimated
from available metadata. As a reference only, the catalog lists `glm-5.3-flash` at $0.45 per
million input tokens and $0.80 per million output tokens: a 2,000-input/1,000-output-token request
would be approximately $0.0017. Provider prices and model availability can change. No genuine
completion request has been verified in this environment because no local key is configured.

## Local setup

Run commands from the repository root unless noted.

### 1. Configure environment

PowerShell:

```powershell
Copy-Item .env.example .env
```

The template keeps `CAIMEX_API_KEY` and `ADMIN_API_KEY` empty. Do not put credentials in frontend code or any `VITE_*` setting. `VITE_API_BASE_URL` is public configuration and defaults to the local backend.

For optional provider analysis, configure a valid CAIMEX key locally only after obtaining/rotating it through the account owner. It is not needed to run tests or browse the existing demo records. Submissions may be persisted before the API reports that provider analysis is unavailable.

### 2. Install backend dependencies

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

`backend/requirements.txt` uses compatible version ranges rather than a fully pinned Python lockfile, so exact Python dependency reproduction is not guaranteed. The frontend uses `frontend/package-lock.json` for deterministic npm installation.

### 3. Initialize an empty local database and start the backend

For a new developer, use a separate empty database path to avoid touching any existing local data. The application creates tables on startup, imports geography when the province table is empty, and seeds three explicitly marked demo records when the problem table is empty.

PowerShell:

```powershell
$env:DATABASE_URL = "sqlite:///./zcip_developer.db"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

The `.db` file is ignored by Git. Keep production databases and backups out of source control. For any public deployment, use persistent storage and a tested backup/restore procedure; do not rely on an ephemeral deployment filesystem.

API documentation and health route:

- `http://127.0.0.1:8000/docs`
- `http://127.0.0.1:8000/health`

### 4. Install and start the frontend

In another PowerShell terminal:

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173/`.

The frontend reads the public API origin from `VITE_API_BASE_URL`. Set it in the root `.env` before starting Vite, or configure the variable in the frontend build environment. This variable must not contain credentials.

## Current user journeys

- Browse challenge submissions and clearly labelled demo records.
- Submit a community problem with geographic selection.
- View problem details, interests, and proposals.
- Browse cluster suggestions and cluster detail pages.
- Use the administrative cluster review screens with the backend's `X-Admin-Key` mechanism.
- View dashboard metrics that distinguish demo counts from genuine-submission distributions.

Cluster matching is baseline text/category similarity. A score or grouping is preliminary evidence, not proof of shared cause. Human review is required before treating a cluster as verified intelligence.

## Testing and quality checks

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

From `frontend/`:

```powershell
npm ci
npm test
npm run lint
npm run build
```

Backend tests use temporary SQLite databases. Tests must not write to the local live database.

## Environment variables

| Variable | Purpose | Default/notes |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy database connection | Local SQLite `zcip.db` if unset |
| `APP_ENV` | Select development/production administrative behavior | `development` |
| `ADMIN_API_KEY` | Shared key for administrative mutations | Empty in template; required for production protected operations |
| `VITE_API_BASE_URL` | Public backend origin consumed by frontend build | `http://127.0.0.1:8000` |
| `CAIMEX_API_KEY` | Backend-only provider credential | Empty in template; required for live CAIMEX requests |
| `CAIMEX_BASE_URL` | Provider endpoint | `https://api.caimex.ai/v1` |
| `CAIMEX_MODEL` | Provider model identifier | `caimex/auto` (listed by current CAIMEX model catalog) |

Never expose `ADMIN_API_KEY` or `CAIMEX_API_KEY` to browser code, logs, screenshots, source control, or `VITE_*` variables.

## Geographic data

The included UN OCHA COD-AB Zimbabwe workbook provides 10 provinces, 91 districts, and 1,961 wards. The importer is repeat-safe and the application imports geography at startup only if no provinces are present.

Source and release are described in the workbook metadata and prior project documentation. Keep attribution with the workbook when redistributing it.

## Publication and deployment limitations

- This repository has not yet been published or deployed.
- There is no GitHub Pages SPA fallback configured.
- The backend CORS allowlist includes the deployed Workers frontend origin and the supported local Vite origins; production must run the updated backend configuration.
- Production hosting must configure an HTTPS frontend origin, a backend API origin, persistent database storage, administrative credentials, and backups.
- GitHub Pages can host only the static frontend; it cannot host this FastAPI backend or persistent SQLite database.
- Current live data is demonstration-only. No genuine submissions or actual clusters are available to demonstrate.
