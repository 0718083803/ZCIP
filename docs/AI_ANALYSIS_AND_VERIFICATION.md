# ZCIP AI Analysis and Verification

## Provider integration

- Backend service: `CaimexClient`.
- Authentication: backend `CAIMEX_API_KEY` bearer credential.
- Timeout: 60 seconds.
- Prompt: structured JSON instructions with Zimbabwe geography and uncertainty requirements.
- Validation: Pydantic `AIAnalysisSchema` and provider response parsing.

## Verification boundary

Provider output is analysis only. It does not create human verification. A verified lifecycle status requires an explicit administrative review action.

## Retry behavior

- Retries require database-backed `analysis_retry_status` state.
- Completed analysis is not unnecessarily retried.
- Concurrent retry is rejected while an in-progress claim is recent.
- Stale claims expire after 15 minutes.
- No more than three claims are allowed per five-minute window per problem.
- Failed retries preserve existing analysis and opportunities.
- Successful retries replace analysis and opportunities in one nested transaction.

## Genuine-provider status

No genuine provider call was performed because no credential was available locally. Mocked response, timeout and malformed-response behavior is tested, but live provider operation remains unverified.
