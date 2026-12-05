# Phase 7 — Dataset Quality Engine

## Scope

Phase 7 adds persisted, repeatable quality evaluations for a single annotation project. It does not adjudicate annotations or change submitted labels.

## New tables

- `quality_check_runs`: immutable snapshots of structural and workflow checks.
- `agreement_runs`: immutable snapshots of paired-reviewer agreement calculations.

Both tables have Row Level Security enabled and direct privileges revoked from Supabase's browser-facing `anon` and `authenticated` roles. The FastAPI server is the access path.

## Quality checks

- Two-reviewer assignment coverage: each project record should have one non-cancelled task for each of two distinct annotators.
- Submission completeness: count submitted and pending tasks. Pending tasks are a warning while annotation is ongoing, not automatically a failure.
- Submission integrity: task/submission status consistency, duplicate submissions per task, and use of the project's pinned guideline version.
- Non-empty text: blank or whitespace-only record text is a failure.
- Potential duplicate text: normalized repeated text is flagged for review, not automatically removed.
- Low confidence: confidence scores 1–2 are a review signal, not proof of incorrect annotation.
- Source-reference coverage: informational only.

Reports contain aggregate counts and do not return record text or individual source labels.

## Agreement calculation

Cohen's kappa is computed only on project records with valid submissions from both distinct annotators:

- Observed agreement: `Po = agreements / paired_records`
- Expected agreement: `Pe = sum(label proportion A * label proportion B)`
- Cohen's kappa: `kappa = (Po - Pe) / (1 - Pe)`

When there are no paired records, or expected agreement is 1.0, kappa is returned as null with an explanatory note. Observed agreement remains separately available when pairs exist.

The confusion matrix is returned sparsely (omitted cells are zero), and its counts and label distributions are based on the paired subset only. The `incomplete_pairs` field records project records that are not yet represented in both reviewers' submitted annotations.

## Source-label alignment is separate

The original BANKING77 `reference_intent` is compared with each annotator's submissions only as a separate aggregate diagnostic. It is named `source_reference_alignment` and is never used to calculate Cohen's kappa. The source labels are benchmark annotations, not independently adjudicated ground truth. No record-level source label or text is returned in quality reports.

## Access control

Only project members with the `admin` or `adjudicator` role can run or read quality reports. Annotators cannot access them through these routes. Database tables remain unavailable to browser-facing Supabase roles.

## API

- `POST /api/v1/quality/projects/{project_id}/checks`
- `GET /api/v1/quality/projects/{project_id}/checks`
- `POST /api/v1/quality/projects/{project_id}/agreement`
- `GET /api/v1/quality/projects/{project_id}/agreement`

## Interpretation cautions

The 385-record balanced pilot contains five examples per each of 77 intents. It is a workflow pilot, not a statistically representative sample for broad claims about production annotation quality. Agreement results must include the number of paired submissions; do not interpret a kappa value without that denominator and the label distribution.
