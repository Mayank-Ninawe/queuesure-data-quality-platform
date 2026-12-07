# Phase 8 — Adjudication and Dataset Governance

## Purpose

Phase 8 adds a controlled post-annotation workflow to QueueSure. It locks independent submissions, exposes paired reviewer decisions only to project adjudicators after the blind-review gate, records final decisions as immutable revisions, and generates a provenance-bearing CSV export only after every project record has a final adjudication.

## Prerequisites

- Phase 6 annotation tables and routes are installed.
- Phase 7 quality tables and routes are installed; Alembic head before this phase is `20261206_0003`.
- A project has exactly two annotator tasks per project record.
- The project has at least one project member with role `adjudicator`.

## Database migration

Migration `20261206_0004` creates:

### `adjudications`

- One row per human decision revision.
- References a `project_records` row and a label from the project's pinned guideline version.
- Unique `(project_record_id, decision_number)`.
- A revision references the preceding decision for the same project record.
- PostgreSQL trigger rejects UPDATE and DELETE. Corrections are new rows, never in-place edits.

### `dataset_exports`

- Immutable export metadata: project, pinned dataset/guideline versions, requester, filename, row count, SHA-256 and manifest.
- Supports CSV output only in this release.
- PostgreSQL trigger rejects UPDATE and DELETE.

Both tables enable RLS and revoke direct table privileges from Supabase's browser-facing `anon` and `authenticated` roles. The FastAPI backend uses its server-side PostgreSQL connection.

## Workflow

1. Admin calls `POST /api/v1/governance/projects/{project_id}/lock`.
2. Lock succeeds only if the project has exactly two tasks per project record and every task is submitted.
3. Project status changes from `active` to `locked`; existing annotation endpoints already reject submissions unless project status is `active`.
4. A project adjudicator calls `GET /api/v1/adjudication/projects/{project_id}/queue`.
5. The queue includes only records with two submitted tasks. It shows decision evidence but does not show annotator user IDs or reference labels.
6. Adjudicator posts a final label and rationale to `POST /api/v1/adjudication/projects/{project_id}/records/{project_record_id}`.
7. A revision requires `revision_reason`; it appends a new decision number and points to the prior decision.
8. When each project record has at least one decision, the project becomes `completed`.
9. An admin or adjudicator calls `POST /api/v1/governance/projects/{project_id}/exports` to download the final CSV.
10. Export metadata and SHA-256 are stored in `dataset_exports`; a corresponding audit event is appended.

## API endpoints

| Method | Endpoint | Access |
|---|---|---|
| POST | `/api/v1/governance/projects/{id}/lock` | Project admin |
| GET | `/api/v1/adjudication/projects/{id}/queue?status=pending\|resolved\|all` | Project adjudicator |
| POST | `/api/v1/adjudication/projects/{id}/records/{project_record_id}` | Project adjudicator |
| GET | `/api/v1/adjudication/projects/{id}/decisions` | Project adjudicator |
| POST | `/api/v1/governance/projects/{id}/exports` | Project admin or adjudicator; completed project only |
| GET | `/api/v1/governance/projects/{id}/exports` | Project admin or adjudicator |

## Security and governance decisions

- Reviewers cannot access the adjudication queue.
- Adjudicators can see paired submitted decisions only after project status is `locked` or `completed`.
- The queue omits reviewer user IDs to reduce identity bias.
- `record_reference_labels` is never joined or serialized in the adjudication queue or exported CSV.
- Final adjudication decisions are append-only. Revisions require a written reason and retain the superseded decision.
- Export is blocked until the project is `completed` and every project record has a final decision.
- CSV is generated in memory and returned as a download. This phase records export metadata and SHA-256 in PostgreSQL, but does not persist the file in Supabase Storage. Durable object storage is a later deployment/storage task.

## Export columns

The CSV includes record and provenance fields: record UUID, source record ID, text, final label key, source split, source row, dataset slug/version, guideline version, project ID, adjudication ID, decision number, adjudicator UUID, decision timestamp and rationale. It does not include original `reference_intent` values.

## Validation

The automated tests cover submission lock gating, adjudicator-only queue access, hidden reference/annotator identity fields, append-only decision revisions, project completion, export eligibility, CSV hash integrity and export metadata history.

## Phase boundary

Phase 8 implements adjudication and governed CSV export. It does not build the React UI, persist CSV files to Supabase Storage, create a regulatory compliance certification, or claim real annotation quality until actual independent reviewers submit decisions.
