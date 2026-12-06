# ZCIP Data Governance

## Community data

ZCIP stores community challenge text, geographic identifiers, affected population descriptions and optional interaction details. Submitters should not provide sensitive identity or precise personal-location data unless explicitly required and governed.

## Geography

Zimbabwe country, province, district and ward identifiers come from the COD-AB workbook. Invalid or fabricated IDs must be rejected. Historical records may remain without reliable geography rather than receiving inferred locations.

## Evidence labels

- Community report: text supplied by a community member.
- AI-generated: provider analysis or hypotheses, never automatically verified.
- Human-verified: explicit administrator/verification action.
- Demo: synthetic records excluded from genuine activity statistics.

## AI content

Provider responses are not permitted to overwrite existing human-verified or successful analysis during a failed retry. AI results must remain clearly distinguishable from verification outcomes.

## Administrative control

Administrative mutations require the existing shared key where configured. Audit records should record actor, action and prior/new status. Public responses must not expose provider or administrative credentials.

## Migration data handling

SQLite rebuild migrations preserve supported problem columns and do not guess ambiguous geography. Temporary-copy migration tests are required before any future production migration.
