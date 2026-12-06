# ZCIP P1 Implementation Plan

## Repository anchor

- Repository root: `C:\dev\ZCIP\ZCIP`
- Existing architecture: FastAPI, SQLAlchemy, SQLite, React/TypeScript/Vite.
- P0 implementation and 40-test backend baseline remain in the local worktree.

## Milestone 1: Reliability

1. Add a repeatable SQLite migration framework that preserves records and rebuilds `community_problems` only when a missing country foreign key is detected.
2. Backfill `country_id` only from verified province or district relationships; leave ambiguous historical records nullable.
3. Replace process-local retry locking/rate limiting with database-backed retry state and conditional row updates.
4. Preserve successful analyses across all provider and database failures.
5. Document Render/Cloudflare persistence, environment, migration and health-check requirements.

## Milestone 2: Innovation Opportunities

- Deferred until Milestone 1 passes repeated migration and retry concurrency tests.
- Implement a separate verified-opportunity lifecycle without converting raw AI opportunities into established findings.

## Milestone 3: Solution Proposals

- Extend the existing solution-proposal model with a complete status lifecycle and human-review controls.

## Milestone 4: Intelligence Dashboard

- Add verified opportunity and proposal activity to the existing dashboard while separating demo records.

## Milestone 5: Product Polish

- Add the opportunity/proposal navigation and workflows only after backend contracts are complete.

## P1 no-go conditions

- Any migration that loses or duplicates community problem records.
- Any retry that overwrites a successful analysis after a failed provider call.
- Any opportunity derived solely from AI output or unverified community reports.
- Any claim of live deployment persistence or provider success without evidence.
