# Phase 6 — Annotation Management Backend

## Scope

This phase adds versioned guidelines, annotation projects, project membership, two-reviewer task assignment, authenticated task retrieval, and immutable first submissions. Adjudication, inter-annotator agreement, reference-label evaluation, and quality analytics remain later phases.

## New tables

- `guideline_versions`: immutable published annotation instruction versions.
- `guideline_labels`: labels with definitions, positive examples, exclusions and edge cases.
- `annotation_projects`: campaign pinned to one imported dataset version and one published guideline version.
- `project_members`: project-scoped user roles.
- `project_records`: records selected for a project.
- `annotation_tasks`: one task per reviewer per project record.
- `annotation_submissions`: append-only first submission, linked to the assigned annotator and exact guideline version.

## Workflow

1. An administrator creates a draft guideline and labels.
2. The administrator publishes it only after every label has a definition and at least one example.
3. The administrator creates a project pinned to an imported dataset version and published guideline version from the same dataset.
4. The administrator adds two annotator members.
5. The administrator creates assignments. Each selected record gets exactly one task for each of the two distinct annotators.
6. Each annotator can read only their own tasks and can submit once per task.
7. The regular task API returns record text and guideline content, never original/reference labels or peer submissions.

## API endpoints

### Guidelines
- `POST /api/v1/guidelines` — administrator creates a draft guideline and its labels.
- `GET /api/v1/guidelines/{guideline_id}` — authenticated read.
- `POST /api/v1/guidelines/{guideline_id}/publish` — administrator publishes a complete draft.

### Projects
- `POST /api/v1/projects` — administrator creates a project.
- `GET /api/v1/projects` — list projects of which the current user is a member.
- `POST /api/v1/projects/{project_id}/members` — administrator adds an annotator or adjudicator.
- `POST /api/v1/projects/{project_id}/assignments` — administrator assigns each selected record to exactly two distinct annotator members and activates the project.
- `GET /api/v1/projects/{project_id}/progress` — project admin/adjudicator progress counts only.

### Annotation tasks
- `GET /api/v1/annotation/tasks` — current user's tasks only.
- `GET /api/v1/annotation/tasks/{task_id}` — current user's task text and pinned guideline.
- `POST /api/v1/annotation/tasks/{task_id}/start` — mark own task in progress.
- `POST /api/v1/annotation/tasks/{task_id}/submit` — append one immutable submission.

## Security and limits

- All new tables have RLS enabled and direct grants revoked for Supabase `anon` and `authenticated` roles. The FastAPI backend remains the only application access path in this phase.
- All endpoints require verified Supabase authentication; administrator operations also require the configured `ADMIN_USER_IDS` allowlist.
- Task ownership is checked against the authenticated user UUID. Requests for another user's task return 404 to avoid confirming its existence.
- Submissions are immutable through the API. Editing/resubmission is not available in this phase.
- The submission label must belong to the project's pinned guideline version.
- Two distinct annotator UUIDs are required. Using two accounts controlled by the same person does not establish independent inter-annotator evidence; describe it as repeat/intra-annotator consistency unless a second person performs the annotation independently.
- The backend does not return `record_reference_labels` or another annotator's submissions from task endpoints.
- The current project membership is an application-level check. A separate hardened RLS test suite and project policies remain future work; do not connect a browser directly to these tables.

## Acceptance

- Alembic revision `20261205_0002` applies after `20261205_0001`.
- All project and guideline tables appear in Supabase with RLS enabled.
- Test suite passes.
- Guideline publish rejects labels missing definitions/examples.
- Project assignment creates two tasks per selected record for two different members.
- Each annotator sees only their own tasks.
- Annotation submission succeeds once and repeat submission is rejected.
- Task responses contain no reference labels or peer submissions.
