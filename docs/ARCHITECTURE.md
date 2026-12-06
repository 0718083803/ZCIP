# ZCIP Architecture

## Runtime

- Frontend: React, TypeScript and Vite.
- Backend: FastAPI and SQLAlchemy.
- Database: SQLite by default; `DATABASE_URL` supports an alternate SQLAlchemy database.
- Geography: authoritative Zimbabwe workbook importer.
- Hosting: Cloudflare Workers frontend and Render backend, no live infrastructure evidence supplied locally.

## Core models

- `Country`, `Province`, `District`, `Ward` and `Locality` define geography.
- `CommunityProblem` stores community reports and verification/analysis state.
- `ProblemAnalysis` stores provider-generated analysis.
- `InnovationOpportunity` currently represents AI-provided opportunities attached to an analysis, not a human-verified opportunity lifecycle.
- `ProblemCluster` and `ClusterMembership` store lexical clustering suggestions.
- `SolutionProposal` stores proposal submissions, but P1 lifecycle expansion is deferred.

## Reliability patterns

- Submission records commit independently from provider analysis.
- Provider retry state is stored on `CommunityProblem`.
- Successful retry replacements use nested transactions and atomic final commits.
- SQLite initialization rebuilds `community_problems` only when the country foreign key is missing.
- Clustering mutations run inside caller-controlled savepoints and do not commit independently.

## Security

- CORS uses explicit frontend origins.
- Administrative routes use `X-Admin-Key` and environment configuration.
- Provider credentials remain in backend environment variables only.
