# ZCIP Zimbabwe Geography Verification Report

Status date: 2026-12-06

## 1. Dataset Source

- Dataset: UN OCHA COD-AB Zimbabwe administrative boundaries
- Package: `cod-ab-zwe`
- Source URL: https://data.humdata.org/dataset/cod-ab-zwe
- Workbook: `zwe_admin_boundaries.xlsx`
- Workbook resource update date: 2026-01-26
- Administrative levels: ADM1 province, ADM2 district, ADM3 ward

The workbook was downloaded into the project root and imported through `backend/app/services/geography.py`. The source and release date are stored in geography records.

## 2. Actual Database Counts

- Provinces: 10
- Districts: 91
- Wards: 1,961
- Province codes: 10 distinct, 10 total
- District codes: 91 distinct, 91 total
- Ward codes: 1,961 distinct, 1,961 total

These counts match the supplied authoritative workbook.

## 3. Relationship Verification

PASS:

- 0 districts have no parent province.
- 0 wards have no parent district.
- 0 duplicate district names within a province.
- 0 duplicate ward names within a district.
- 0 community problems reference missing provinces, districts or wards.
- The second importer run added 0 duplicate records.
- Province and district API filtering returns parent-related records only.
- Invalid province and district IDs return HTTP 404.
- Mismatched province/district and district/ward submissions return HTTP 422.

## 4. API Verification

PASS:

- `GET /api/locations/provinces` returned 10 provinces.
- `GET /api/locations/districts?province_id={id}` filters by province.
- `GET /api/locations/wards?district_id={id}` filters by district.
- Existing text-only problem submissions remain accepted.
- Problem responses expose text fallbacks and optional structured names.

## 5. Frontend Cascade Verification

PASS:

- Province dropdown loads all 10 provinces.
- District dropdown starts disabled.
- Ward dropdown starts disabled.
- Selecting Mashonaland Central loaded 10 districts.
- Selecting a district loaded 21 wards in the tested Bindura selection.
- Province change clears district and ward selections.
- District change clears the ward selection.
- Stable `province-select`, `district-select` and `ward-select` test IDs and ARIA labels are present.
- Submission controls remain disabled until required form fields are valid.

NOT TESTED:

- Completion of a browser submission against live CAIMEX is intentionally blocked after key removal.

## 6. Backward Compatibility

PASS:

- Existing text-only province and district columns remain in the problem model.
- Cards and detail pages fall back to text names when IDs are absent.
- No historical record is assigned an inferred ward.
- Structured IDs are optional for legacy submissions.

## 7. Mobile and Layout

PASS:

- 1440px: no detected overflow.
- 768px: no detected overflow.
- 390px: no detected overflow.
- 320px: horizontal document overflow was corrected; final document width equals viewport width.
- Geography selects remain accessible and form grids reduce to one column on mobile.

## 8. SQLite Integrity

PASS:

- SQLAlchemy geography foreign keys are declared.
- A SQLite `connect` event enables `PRAGMA foreign_keys=ON` for every connection.
- Existing database migration adds missing location columns.
- No invalid structured geography references exist in current problem records.

PARTIAL:

- Raw sqlite3 connections outside SQLAlchemy do not have foreign keys enabled because SQLite requires per-connection configuration. ZCIP application connections are protected.

## 9. Test and Build Results

- Backend tests: 10 passed.
- Frontend production build: passed.
- Frontend lint: passed with 5 `react(set-state-in-effect)` warnings and no errors.
- Importer rerun: passed, no duplicate records.
- Live province endpoint: passed, 10 records.
- Browser cascade: passed.
- Mobile viewport: passed at 1440, 768, 390 and 320 px.

## 10. Security Findings

FAIL / REQUIRED ACTION:

- The previously exposed CAIMEX key must be considered compromised.
- `.env` no longer contains that key.
- `.env` is ignored by Git configuration.
- The key is not present in frontend source or frontend build assets.
- Live CAIMEX requests remain disabled until the owner rotates the key and configures a replacement locally.

## 11. Files Modified

- `backend/app/models.py`
- `backend/app/database.py`
- `backend/app/services/geography.py`
- `backend/app/api/locations.py`
- `backend/app/api/problems.py`
- `backend/app/schemas.py`
- `backend/tests/test_backend.py`
- `frontend/src/App.tsx`
- `frontend/src/App.css`
- `frontend/src/index.css`
- `README.md`
- `docs/PHASE_2_COMPLETION_REPORT.md`

## 12. Remaining Limitations

- The geographic workbook is retained locally but should be version-controlled or documented in deployment storage.
- No Zimbabwe map boundary rendering is implemented.
- Ward selection is optional.
- Live CAIMEX submission is blocked until a rotated key is configured.
- Lint warnings about synchronous state in effects remain and are not build blockers.

## 13. Readiness Assessment

PARTIAL / GEOGRAPHY FOUNDATION TRUSTWORTHY:

The Zimbabwe geography foundation is complete enough to proceed with national province/district/ward discovery: official data is imported, relationships are validated, backend filters work, frontend cascading selectors work, and existing submissions remain compatible. Problem clustering and later intelligence features should not begin until the security key is rotated and live analysis is re-enabled intentionally.
