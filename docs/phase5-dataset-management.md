# Phase 5 — Dataset Management Backend

## Implemented scope

- Alembic-managed PostgreSQL schema for datasets, dataset versions, records, protected reference labels, and audit events.
- Admin allowlist based on Supabase Auth user UUIDs.
- Authenticated dataset and version listing.
- Admin-only dataset and version creation.
- CSV import into a draft dataset version, performed transactionally.
- BANKING77 pilot-specific validation: 385 rows, 77 intents, five rows per intent, train split only.
- Record listing intentionally omits `reference_intent`.
- Dataset import event stored in `audit_events`.

## Tables

- `datasets`
- `dataset_versions`
- `records`
- `record_reference_labels`
- `audit_events`

## API

- `GET /api/v1/datasets`
- `POST /api/v1/datasets` (administrator)
- `GET /api/v1/datasets/{dataset_id}/versions`
- `POST /api/v1/datasets/{dataset_id}/versions` (administrator)
- `POST /api/v1/datasets/{dataset_id}/versions/{version_id}/records/import` (administrator)
- `GET /api/v1/datasets/{dataset_id}/versions/{version_id}/records`

## Security notes

- Add the UUID of the designated administrator to `ADMIN_USER_IDS` in local `.env`.
- Database connection credentials remain server-side only.
- Reference labels are stored separately and never included in the ordinary record-list response.
- Project-membership authorization and database RLS hardening remain subsequent work; do not expose the database connection to browser clients.
- Imported versions are immutable through the current API. Re-importing into a non-empty or imported version is rejected.
