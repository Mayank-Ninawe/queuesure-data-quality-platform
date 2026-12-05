# QueueSure — Database Architecture

**Phase:** 3 — Database Architecture  
**Database:** Supabase PostgreSQL  
**Status:** Architecture baseline; implementation and RLS policies are scheduled for later phases.

## 1. Goals and design rules

QueueSure stores customer-support records, versioned annotation guidelines, independent reviewer decisions, adjudication outcomes, quality checks, agreement calculations, exports, and an audit trail.

The design follows these rules:

1. **Blind annotation by structure, not by UI convention.** Reference labels are stored in a separate table from the text records. Annotator database access must not include that table.
2. **Independent submissions.** Each reviewer receives a separate task for a record. A reviewer cannot read another reviewer's submission while independently annotating.
3. **Append-only decisions.** Submitted annotations and audit events are not silently overwritten. Corrections create a new submission or a new adjudication revision.
4. **Versioned inputs.** A project is pinned to one dataset version and one guideline version. Changing either requires a new version and an explicitly created project or controlled project revision.
5. **Traceability.** Every imported record has a stable source identifier, original split, source row number and content hash where available.
6. **No fake quality claims.** Agreement is computed from independent annotator submissions. Reference-label alignment is a separate evaluation and is never called inter-annotator agreement.
7. **Least privilege.** User roles are assigned per project. Database Row Level Security (RLS) will enforce access rules; hiding a column in React is not a security control.

## 2. Core entity relationship diagram

```mermaid
erDiagram
    AUTH_USERS ||--|| PROFILES : has
    PROFILES ||--o{ PROJECT_MEMBERS : joins
    ANNOTATION_PROJECTS ||--o{ PROJECT_MEMBERS : includes

    DATASETS ||--o{ DATASET_VERSIONS : versions
    DATASET_VERSIONS ||--o{ RECORDS : contains
    RECORDS ||--o| RECORD_REFERENCE_LABELS : has_reference

    DATASETS ||--o{ GUIDELINE_VERSIONS : owns
    GUIDELINE_VERSIONS ||--o{ GUIDELINE_LABELS : defines

    DATASET_VERSIONS ||--o{ ANNOTATION_PROJECTS : used_by
    GUIDELINE_VERSIONS ||--o{ ANNOTATION_PROJECTS : governs
    ANNOTATION_PROJECTS ||--o{ PROJECT_RECORDS : scopes
    RECORDS ||--o{ PROJECT_RECORDS : selected_for

    PROJECT_RECORDS ||--o{ ANNOTATION_TASKS : assigned_as
    PROFILES ||--o{ ANNOTATION_TASKS : annotates
    ANNOTATION_TASKS ||--o{ ANNOTATION_SUBMISSIONS : receives
    GUIDELINE_LABELS ||--o{ ANNOTATION_SUBMISSIONS : selected_label

    PROJECT_RECORDS ||--o{ ADJUDICATIONS : resolved_by
    PROFILES ||--o{ ADJUDICATIONS : adjudicates
    GUIDELINE_LABELS ||--o{ ADJUDICATIONS : final_label

    ANNOTATION_PROJECTS ||--o{ QUALITY_CHECK_RUNS : checked_by
    QUALITY_CHECK_RUNS ||--o{ QUALITY_CHECK_RESULTS : produces
    ANNOTATION_PROJECTS ||--o{ AGREEMENT_RUNS : measures
    ANNOTATION_PROJECTS ||--o{ DATASET_EXPORTS : exports
    PROFILES ||--o{ AUDIT_EVENTS : acts
```

`auth.users` is managed by Supabase Auth. `profiles.id` mirrors the Auth user UUID; application tables reference `profiles` rather than duplicating authentication data.

## 3. Tables and responsibilities

### Identity and project membership

| Table | Responsibility | Important fields / constraints |
|---|---|---|
| `profiles` | App-facing profile linked to Supabase Auth | `id` PK = `auth.users.id`; `display_name`; timestamps |
| `annotation_projects` | A bounded annotation campaign | Fixed `dataset_version_id` and `guideline_version_id`; status; creator; timestamps |
| `project_members` | Assigns a role to a user within a project | `(project_id, user_id)` PK; role is `admin`, `annotator` or `adjudicator`; one role per user per project in the pilot |

There is no separate organization/tenant table in the first portfolio release. Project membership is the access boundary. This avoids building a multi-tenant product before the pilot needs it.

### Dataset and provenance

| Table | Responsibility | Important fields / constraints |
|---|---|---|
| `datasets` | Logical dataset identity and source attribution | Name, source name/URL, licence code/URL, description, creator |
| `dataset_versions` | Immutable imported snapshot | Dataset ID, version number, status, change summary, source file hashes and split counts in a provenance manifest |
| `records` | Text records in a specific dataset version | Dataset-version ID, source record ID, text, source split, source row number, content hash, metadata; unique source ID within a version |
| `record_reference_labels` | Original/reference label kept separately | Record ID PK/FK, source reference intent key; never granted to annotators |

`records` must not contain `reference_intent` or another original label column. For Banking77, the original `category` value is imported into `record_reference_labels.reference_intent_key`. The official test split remains stored as source data but is not placed into the pilot annotation project.

### Guidelines and label taxonomy

| Table | Responsibility | Important fields / constraints |
|---|---|---|
| `guideline_versions` | Versioned annotation instructions for a dataset | Dataset ID, version number, title, status, change summary, creator, published timestamp |
| `guideline_labels` | One intent definition in a guideline version | Guideline-version ID, stable label key, display name, definition, positive examples, exclusions and edge cases; unique label key within a version |

A published guideline version is read-only. A guideline change creates a new version. Annotation tasks and submissions retain the exact guideline version used at the time.

### Assignment and independent annotation

| Table | Responsibility | Important fields / constraints |
|---|---|---|
| `project_records` | Records included in one annotation project | Project ID + record ID unique; stores the pinned dataset-version ID to enforce version consistency |
| `annotation_tasks` | One record assignment to one annotator | Project-record ID, annotator ID, assigned-by, status and timestamps; unique `(project_record_id, annotator_id)` prevents duplicate assignment to the same reviewer |
| `annotation_submissions` | Immutable submitted label decision | Task ID, submitter ID, submission number, guideline-version ID, selected guideline label, optional confidence/rationale, timestamp; unique `(task_id, submission_number)` |

The pilot creates two tasks per record for two different annotators. For 385 records, the target is 770 independent submissions. Assignments should be balanced so each reviewer receives the same records, but neither reviewer can read the other's answers before submission lock.

A submission is append-only. A correction is a new numbered submission under a controlled correction workflow; it is not an update that erases the prior decision.

### Adjudication and quality evidence

| Table | Responsibility | Important fields / constraints |
|---|---|---|
| `adjudications` | Human resolution of disagreement | Project-record ID, adjudicator, guideline version, final label, decision number, rationale, status and timestamps |
| `quality_check_runs` | One execution of a named quality ruleset | Project, check type, ruleset version, status, executor, start/end times, summary JSON |
| `quality_check_results` | Individual rule outcome | Run ID, optional project-record ID, rule code, severity, pass/fail, message and details JSON |
| `agreement_runs` | Reproducible agreement calculation | Project, two distinct annotator IDs, item count, observed agreement, expected agreement, Cohen's kappa, algorithm version, calculation details |
| `dataset_exports` | Export request and result metadata | Project, dataset version, format, status, record count, storage object key, file hash, requester and timestamps |
| `audit_events` | Append-only action history | Actor, project, action, entity type/ID, before/after JSON snapshots, timestamp |

For this two-reviewer pilot, Cohen's kappa is calculated from the two independent submissions on the same records. If the design later expands to more than two annotators, add a suitable multi-rater agreement method rather than treating a pairwise result as a single overall score.

## 4. Relationship and integrity rules

1. One dataset has many dataset versions; each record belongs to exactly one dataset version.
2. One dataset has many guideline versions; each guideline version contains its own label definitions.
3. An annotation project pins exactly one dataset version and one guideline version from the same logical dataset.
4. A project contains selected records through `project_records`; not every source record must be annotated.
5. Each project record can have multiple annotation tasks, but a given annotator can receive it only once in that project.
6. An annotation submission must belong to the task's assigned annotator and use a label from the project's pinned guideline version. Enforce this with composite foreign keys where practical and a database constraint/trigger or backend transaction for cross-table rules.
7. The two independent tasks for a pilot record must be assigned to different users.
8. An adjudication must be made by a project member with the `adjudicator` role and must use a label from the pinned guideline version.
9. Published dataset and guideline versions are immutable. New versions represent changes.
10. Submitted annotations, adjudications and audit events are not hard-deleted through normal application flows.
11. Store timestamps as `timestamptz` in UTC.
12. Use UUID primary keys for application entities; use a `bigint` identity or UUID for audit-event IDs.

## 5. Access-control matrix

This is the intended behavior. Exact SQL RLS policies and automated allow/deny tests are implemented in a later phase.

| Data/action | Admin | Assigned annotator | Adjudicator |
|---|---:|---:|---:|
| Read project settings and guideline version | Yes | Yes | Yes |
| Read text of records in project | Yes | Only own assigned tasks | Yes, for assigned project |
| Read own task and status | Yes | Yes | Yes |
| Read another annotator's task submission before lock | No by default | No | No before review gate |
| Read peer submissions after both independent tasks are submitted/locked | Yes, controlled | No | Yes |
| Read original/reference labels | Controlled evaluation access only | **Never** | Only after blind submissions are locked, when needed |
| Submit an annotation | Not by admin privilege alone | Own assigned tasks only | Not by adjudicator privilege alone |
| Finalize adjudication | No by admin privilege alone | No | Yes, for assigned project |
| View audit history | Yes | Own relevant events only, if exposed | Project-relevant events |
| Manage project membership | Yes | No | No |

A person should not be assigned as both an annotator and adjudicator in the same pilot project. This reduces conflicts of interest and accidental exposure to peer labels.

## 6. Supabase security architecture

- Enable RLS on every table exposed through Supabase's Data API.
- Start with no access, then grant only the SQL privileges needed by `authenticated` users and define explicit per-operation policies.
- Use `auth.uid()` to bind a request to its authenticated user and check project membership for project-scoped access.
- Keep `record_reference_labels` inaccessible to annotators. The strongest protection is the separate table and no annotator `SELECT` grant/policy—not a hidden React field.
- Keep peer annotation submissions inaccessible to annotators. Only the assigned submitter can read their own submission; adjudicator access is conditional on the blind-review gate.
- Never place Supabase secret/service-role keys in Vite variables or browser code. Use privileged credentials only in trusted server-side operations.
- Index foreign keys and columns used by RLS predicates, such as `project_id`, `user_id`, `annotator_id`, `record_id` and task status where appropriate.
- Add database tests for both allowed and denied access cases. A policy that merely appears to work in the UI is not sufficient evidence.

Official reference: [Supabase Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security). Supabase recommends enabling RLS, matching grants to the app, writing per-operation policies, indexing policy-filter columns and testing both allowed and denied behavior.

## 7. Recommended indexes and uniqueness constraints

At minimum, the implementation should include:

- `dataset_versions(dataset_id, version_number)` unique.
- `records(dataset_version_id, source_record_id)` unique.
- `records(dataset_version_id, source_split)` index.
- `guideline_versions(dataset_id, version_number)` unique.
- `guideline_labels(guideline_version_id, label_key)` unique.
- `project_members(project_id, user_id)` primary key and an index on `user_id` for membership lookups.
- `project_records(project_id, record_id)` unique.
- `annotation_tasks(project_record_id, annotator_id)` unique and an index on `(annotator_id, status)`.
- `annotation_submissions(task_id, submission_number)` unique.
- `adjudications(project_record_id, decision_number)` unique.
- `quality_check_results(run_id)` index.
- `agreement_runs(project_id, calculated_at)` index.
- `audit_events(project_id, created_at)` index.

Add more indexes only when supported by real query patterns or query-plan evidence.

## 8. Agreement and reference-label evaluation are separate

**Inter-annotator agreement:** compare Reviewer A's submission with Reviewer B's submission for the same records and same guideline version. For the two-reviewer pilot, compute observed agreement, expected agreement and Cohen's kappa.

**Reference-label alignment:** separately compare an adjudicated or individual annotation with the original BANKING77 `category` label. The original label is a benchmark reference, not guaranteed ground truth for QueueSure's guideline interpretation.

Do not use a reference label as one of the two annotators in a Cohen's kappa calculation. Do not report a reference-label match rate as inter-annotator agreement.

## 9. Scope decisions for the first release

- Single portfolio workspace with project-scoped roles; no organization billing or tenant hierarchy.
- Banking77 pilot first; schema supports other text-intent datasets later.
- No LLM auto-labelling in the core workflow.
- No live banking customer data; use the public benchmark and synthetic examples only.
- No automatic overwriting of original dataset files.
- No deletion of submitted annotation history via the normal UI.
- Database migrations and RLS policy tests will be added when the Supabase project and backend foundation are configured.

## 10. Acceptance checklist for Phase 3

- [ ] The schema document is saved in `docs/database_schema.md`.
- [ ] The database decision record is saved in `docs/decisions/ADR-003-database.md`.
- [ ] Team members understand why reference labels are stored separately.
- [ ] Project, dataset version and guideline version relationships are understood.
- [ ] The two-reviewer blind workflow is represented by separate tasks and submissions.
- [ ] The RLS matrix and required indexes are documented.
- [ ] The docs are committed and pushed.

**Phase boundary:** This phase defines the architecture. It does not create a Supabase project, store secrets, execute schema migrations, or claim that RLS is already active. Those are later implementation steps.
