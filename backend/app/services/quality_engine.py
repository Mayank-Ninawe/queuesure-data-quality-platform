from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    AnnotationProject,
    AnnotationSubmission,
    AnnotationTask,
    GuidelineLabel,
    ProjectRecord,
    Record,
    RecordReferenceLabel,
)


def _check(key: str, status: str, observed: Any, message: str) -> dict:
    return {
        "key": key,
        "status": status,
        "observed": observed,
        "message": message,
    }


def build_quality_report(db: Session, project: AnnotationProject) -> dict:
    """Evaluate structural and workflow quality for one annotation project.

    The report contains aggregates only. It never returns record text or
    individual reference labels.
    """
    record_rows = db.execute(
        select(ProjectRecord.id, ProjectRecord.record_id, Record.text_content)
        .join(Record, Record.id == ProjectRecord.record_id)
        .where(ProjectRecord.project_id == project.id)
    ).all()
    project_record_ids = {row.id for row in record_rows}
    project_record_count = len(record_rows)

    task_rows = list(db.scalars(
        select(AnnotationTask)
        .join(ProjectRecord, ProjectRecord.id == AnnotationTask.project_record_id)
        .where(ProjectRecord.project_id == project.id)
    ).all())

    tasks_by_record: dict[uuid.UUID, list[AnnotationTask]] = defaultdict(list)
    for task in task_rows:
        tasks_by_record[task.project_record_id].append(task)

    submission_rows = db.execute(
        select(AnnotationSubmission, GuidelineLabel)
        .join(AnnotationTask, AnnotationTask.id == AnnotationSubmission.task_id)
        .join(ProjectRecord, ProjectRecord.id == AnnotationTask.project_record_id)
        .join(GuidelineLabel, GuidelineLabel.id == AnnotationSubmission.guideline_label_id)
        .where(ProjectRecord.project_id == project.id)
    ).all()

    submission_counts: Counter = Counter()
    invalid_guideline_submissions = 0
    low_confidence_submissions = 0
    missing_rationale_submissions = 0

    for submission, label in submission_rows:
        submission_counts[submission.task_id] += 1
        if (
            submission.guideline_version_id != project.guideline_version_id
            or label.guideline_version_id != project.guideline_version_id
        ):
            invalid_guideline_submissions += 1
        if submission.confidence_score is not None and submission.confidence_score <= 2:
            low_confidence_submissions += 1
        if not (submission.rationale or "").strip():
            missing_rationale_submissions += 1

    submitted_task_count = sum(task.status == "submitted" for task in task_rows)
    pending_task_count = sum(
        task.status != "submitted" or submission_counts[task.id] == 0
        for task in task_rows
    )
    duplicate_submission_tasks = sum(
        count > 1 for count in submission_counts.values()
    )
    status_submission_mismatches = sum(
        (task.status == "submitted" and submission_counts[task.id] != 1)
        or (task.status != "submitted" and submission_counts[task.id] > 0)
        for task in task_rows
    )

    active_assigned_reviewers = {
        task.annotator_id for task in task_rows if task.status != "cancelled"
    }
    missing_assignment_slots = 0
    extra_assignment_slots = 0
    records_with_unexpected_assignments = 0
    for project_record_id in project_record_ids:
        assigned_count = len({
            task.annotator_id
            for task in tasks_by_record.get(project_record_id, [])
            if task.status != "cancelled"
        })
        if assigned_count != 2:
            records_with_unexpected_assignments += 1
        missing_assignment_slots += max(0, 2 - assigned_count)
        extra_assignment_slots += max(0, assigned_count - 2)

    normalized_texts = Counter(
        (row.text_content or "").strip().casefold()
        for row in record_rows
        if (row.text_content or "").strip()
    )
    blank_text_records = sum(not (row.text_content or "").strip() for row in record_rows)
    duplicate_text_groups = sum(count > 1 for count in normalized_texts.values())
    duplicate_text_excess_records = sum(
        count - 1 for count in normalized_texts.values() if count > 1
    )

    reference_label_records = db.scalar(
        select(func.count())
        .select_from(RecordReferenceLabel)
        .join(ProjectRecord, ProjectRecord.record_id == RecordReferenceLabel.record_id)
        .where(ProjectRecord.project_id == project.id)
    ) or 0

    expected_tasks = project_record_count * 2
    actual_tasks = len(task_rows)
    reviewer_count = len(active_assigned_reviewers)

    checks = [
        _check(
            "two_reviewer_assignment_coverage",
            "pass" if (
                project_record_count > 0
                and reviewer_count == 2
                and records_with_unexpected_assignments == 0
                and actual_tasks == expected_tasks
            ) else "fail",
            {
                "project_records": project_record_count,
                "distinct_assigned_reviewers": reviewer_count,
                "expected_tasks": expected_tasks,
                "actual_tasks": actual_tasks,
                "records_with_unexpected_assignments": records_with_unexpected_assignments,
                "missing_assignment_slots": missing_assignment_slots,
                "extra_assignment_slots": extra_assignment_slots,
            },
            "Each project record should have one assignment for each of two distinct reviewers.",
        ),
        _check(
            "submission_completeness",
            "pass" if pending_task_count == 0 else "warning",
            {
                "submitted_tasks": submitted_task_count,
                "pending_tasks": pending_task_count,
                "total_tasks": actual_tasks,
            },
            "Pending tasks are expected while annotation is in progress; all tasks should be submitted before final evaluation.",
        ),
        _check(
            "submission_integrity",
            "pass" if (
                status_submission_mismatches == 0
                and duplicate_submission_tasks == 0
                and invalid_guideline_submissions == 0
            ) else "fail",
            {
                "task_submission_status_mismatches": status_submission_mismatches,
                "tasks_with_multiple_submissions": duplicate_submission_tasks,
                "submissions_using_wrong_guideline_version": invalid_guideline_submissions,
            },
            "Submitted tasks should have exactly one submission, and every submission must use the project's pinned guideline version.",
        ),
        _check(
            "non_empty_record_text",
            "pass" if blank_text_records == 0 else "fail",
            {"blank_or_whitespace_only_records": blank_text_records},
            "Project records should contain non-empty customer-support text.",
        ),
        _check(
            "potential_duplicate_text",
            "warning" if duplicate_text_excess_records else "pass",
            {
                "duplicate_text_groups": duplicate_text_groups,
                "duplicate_text_excess_records": duplicate_text_excess_records,
            },
            "Repeated text is flagged for review, not automatically removed; legitimate repeated messages may exist.",
        ),
        _check(
            "low_confidence_submissions",
            "warning" if low_confidence_submissions else "pass",
            {"confidence_scores_1_or_2": low_confidence_submissions},
            "Low confidence is a review signal, not proof that an annotation is incorrect.",
        ),
        _check(
            "source_reference_coverage",
            "info",
            {
                "records_with_source_reference_label": reference_label_records,
                "project_records": project_record_count,
            },
            "Source-label coverage is informational and is not an inter-annotator agreement measure or a gold-standard accuracy claim.",
        ),
    ]

    statuses = {item["status"] for item in checks}
    overall_status = "fail" if "fail" in statuses else (
        "warning" if "warning" in statuses else "pass"
    )
    summary = {
        "project_record_count": project_record_count,
        "expected_task_count": expected_tasks,
        "actual_task_count": actual_tasks,
        "submitted_task_count": submitted_task_count,
        "pending_task_count": pending_task_count,
        "submission_count": len(submission_rows),
        "missing_rationale_submissions": missing_rationale_submissions,
        "reference_label_records": reference_label_records,
    }
    return {
        "overall_status": overall_status,
        "checks": checks,
        "summary": summary,
    }


def build_agreement_report(db: Session, project: AnnotationProject) -> dict:
    """Compute Cohen's kappa using paired independent submissions only.

    Original source labels are compared separately and reported only as
    aggregate alignment metrics per annotator.
    """
    from app.db.models import ProjectMember

    annotator_ids = list(db.scalars(
        select(ProjectMember.user_id)
        .where(
            ProjectMember.project_id == project.id,
            ProjectMember.role == "annotator",
        )
        .order_by(ProjectMember.user_id)
    ).all())
    if len(annotator_ids) != 2 or annotator_ids[0] == annotator_ids[1]:
        raise ValueError("Agreement calculation requires exactly two distinct annotator members.")

    annotator_a, annotator_b = annotator_ids
    project_record_count = db.scalar(
        select(func.count()).select_from(ProjectRecord).where(ProjectRecord.project_id == project.id)
    ) or 0

    rows = db.execute(
        select(
            ProjectRecord.record_id,
            AnnotationTask.annotator_id,
            AnnotationSubmission.submission_number,
            GuidelineLabel.label_key,
            AnnotationSubmission.guideline_version_id,
            GuidelineLabel.guideline_version_id,
        )
        .join(AnnotationTask, AnnotationTask.project_record_id == ProjectRecord.id)
        .join(AnnotationSubmission, AnnotationSubmission.task_id == AnnotationTask.id)
        .join(GuidelineLabel, GuidelineLabel.id == AnnotationSubmission.guideline_label_id)
        .where(ProjectRecord.project_id == project.id)
        .order_by(AnnotationSubmission.submission_number.asc(), AnnotationSubmission.submitted_at.asc())
    ).all()

    labels_by_record: dict[uuid.UUID, dict[uuid.UUID, str]] = defaultdict(dict)
    for record_id, annotator_id, _, label_key, submission_guideline_id, label_guideline_id in rows:
        if annotator_id not in {annotator_a, annotator_b}:
            continue
        if (
            submission_guideline_id != project.guideline_version_id
            or label_guideline_id != project.guideline_version_id
        ):
            continue
        labels_by_record[record_id].setdefault(annotator_id, label_key)

    label_keys = list(db.scalars(
        select(GuidelineLabel.label_key)
        .where(GuidelineLabel.guideline_version_id == project.guideline_version_id)
        .order_by(GuidelineLabel.label_key)
    ).all())
    matrix_counts: dict[str, Counter] = defaultdict(Counter)
    pairs: list[tuple[str, str, uuid.UUID]] = []
    for record_id, by_annotator in labels_by_record.items():
        if annotator_a in by_annotator and annotator_b in by_annotator:
            pairs.append((by_annotator[annotator_a], by_annotator[annotator_b], record_id))

    distribution_a: Counter = Counter()
    distribution_b: Counter = Counter()
    agreements = 0
    for label_a, label_b, _ in pairs:
        if label_a not in label_keys or label_b not in label_keys:
            continue
        matrix_counts[label_a][label_b] += 1
        distribution_a[label_a] += 1
        distribution_b[label_b] += 1
        agreements += int(label_a == label_b)

    matrix = {key: dict(matrix_counts[key]) for key in label_keys if matrix_counts[key]}
    compared_records = len(pairs)
    observed = agreements / compared_records if compared_records else None
    expected = None
    kappa = None
    kappa_note = None
    if compared_records:
        expected = sum(
            (distribution_a[label] / compared_records)
            * (distribution_b[label] / compared_records)
            for label in label_keys
        )
        if abs(1.0 - expected) < 1e-12:
            kappa_note = (
                "Cohen's kappa is undefined because expected agreement is 1.0; "
                "observed agreement is reported separately."
            )
        else:
            kappa = (observed - expected) / (1.0 - expected)

    # Compare submitted labels with source labels as a separate diagnostic.
    reference_rows = db.execute(
        select(
            ProjectRecord.record_id,
            AnnotationTask.annotator_id,
            GuidelineLabel.label_key,
            RecordReferenceLabel.reference_intent,
        )
        .join(AnnotationTask, AnnotationTask.project_record_id == ProjectRecord.id)
        .join(AnnotationSubmission, AnnotationSubmission.task_id == AnnotationTask.id)
        .join(GuidelineLabel, GuidelineLabel.id == AnnotationSubmission.guideline_label_id)
        .join(RecordReferenceLabel, RecordReferenceLabel.record_id == ProjectRecord.record_id)
        .where(
            ProjectRecord.project_id == project.id,
            AnnotationSubmission.guideline_version_id == project.guideline_version_id,
            GuidelineLabel.guideline_version_id == project.guideline_version_id,
        )
    ).all()

    ref_counts = {
        str(annotator_a): {"compared_records": 0, "matches": 0, "alignment": None},
        str(annotator_b): {"compared_records": 0, "matches": 0, "alignment": None},
    }
    for _, annotator_id, label_key, reference_intent in reference_rows:
        key = str(annotator_id)
        if key not in ref_counts:
            continue
        ref_counts[key]["compared_records"] += 1
        ref_counts[key]["matches"] += int(label_key == reference_intent)

    for stats in ref_counts.values():
        denominator = stats["compared_records"]
        stats["alignment"] = (stats["matches"] / denominator) if denominator else None

    return {
        "annotator_a_id": annotator_a,
        "annotator_b_id": annotator_b,
        "total_project_records": project_record_count,
        "compared_records": compared_records,
        "incomplete_pairs": max(0, project_record_count - compared_records),
        "agreements": agreements,
        "observed_agreement": round(observed, 6) if observed is not None else None,
        "expected_agreement": round(expected, 6) if expected is not None else None,
        "cohen_kappa": round(kappa, 6) if kappa is not None else None,
        "kappa_note": kappa_note,
        "confusion_matrix": matrix,
        "label_distribution": {
            "annotator_a": dict(distribution_a),
            "annotator_b": dict(distribution_b),
        },
        "source_reference_alignment": ref_counts,
    }
