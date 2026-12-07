import uuid
from collections import defaultdict
from typing import Literal
from app.services.workspace_access import require_project_access
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas.governance import (
    AdjudicationCreate,
    AdjudicationDecisionRead,
    AdjudicationEvidenceRead,
    AdjudicationQueueItem,
    AdjudicationQueueRead,
    AdjudicationRead,
)
from app.core.security import UserIdentity, get_current_user
from app.db.models import (
    Adjudication,
    AnnotationProject,
    AnnotationSubmission,
    AnnotationTask,
    AuditEvent,
    GuidelineLabel,
    ProjectMember,
    ProjectRecord,
    Record,
)
from app.db.session import get_db

router = APIRouter(prefix="/adjudication", tags=["Adjudication"])

# QueueSure optimized adjudication queue: batched reads, no per-record query loop.


def _authorized_adjudicator(
    db: Session,
    project_id: uuid.UUID,
    user: UserIdentity,
) -> AnnotationProject:
    project, _, _ = require_project_access(
        db,
        project_id,
        user.user_id,
        allowed_project_roles={"adjudicator"},
    )

    if project.status not in {"locked", "completed"}:
        raise HTTPException(
            status_code=409,
            detail="Independent submissions must be locked before adjudication begins.",
        )

    return project


def _latest_decision(db: Session, project_record_id: uuid.UUID) -> Adjudication | None:
    return db.scalar(
        select(Adjudication)
        .where(Adjudication.project_record_id == project_record_id)
        .order_by(Adjudication.decision_number.desc())
        .limit(1)
    )


def _decision_read(db: Session, decision: Adjudication) -> AdjudicationDecisionRead:
    label = db.get(GuidelineLabel, decision.guideline_label_id)
    return AdjudicationDecisionRead(
        id=decision.id,
        project_record_id=decision.project_record_id,
        label_key=label.label_key,
        display_name=label.display_name,
        decision_number=decision.decision_number,
        rationale=decision.rationale,
        revision_reason=decision.revision_reason,
        supersedes_adjudication_id=decision.supersedes_adjudication_id,
        adjudicator_id=decision.adjudicator_id,
        decided_at=decision.decided_at,
    )


@router.get("/projects/{project_id}/queue", response_model=AdjudicationQueueRead)
def adjudication_queue(
    project_id: uuid.UUID,
    queue_status: Literal["pending", "resolved", "all"] = Query(default="pending", alias="status"),
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    """Return the adjudication queue using a small, bounded number of database queries.

    The previous implementation queried tasks, submissions, labels, records, and
    decisions separately for every project record. That created thousands of
    database round trips for a 385-record project and could exceed API read timeouts.
    This implementation batches those reads and keeps the response schema unchanged.
    """
    project = _authorized_adjudicator(db, project_id, current_user)

    project_rows = db.execute(
        select(ProjectRecord, Record)
        .join(Record, Record.id == ProjectRecord.record_id)
        .where(ProjectRecord.project_id == project_id)
        .order_by(ProjectRecord.created_at, ProjectRecord.id)
    ).all()
    if not project_rows:
        return AdjudicationQueueRead(
            project_id=project.id,
            project_status=project.status,
            eligible_records=0,
            incomplete_record_pairs=0,
            items=[],
        )

    project_record_ids = [project_record.id for project_record, _record in project_rows]

    task_rows = db.scalars(
        select(AnnotationTask)
        .where(AnnotationTask.project_record_id.in_(project_record_ids))
        .order_by(AnnotationTask.project_record_id, AnnotationTask.assigned_at, AnnotationTask.id)
    ).all()
    tasks_by_record = defaultdict(list)
    for task in task_rows:
        tasks_by_record[task.project_record_id].append(task)

    task_ids = [task.id for task in task_rows]
    submissions_by_task = {}
    if task_ids:
        latest_submission_numbers = (
            select(
                AnnotationSubmission.task_id.label("task_id"),
                func.max(AnnotationSubmission.submission_number).label("latest_number"),
            )
            .where(AnnotationSubmission.task_id.in_(task_ids))
            .group_by(AnnotationSubmission.task_id)
            .subquery()
        )
        submission_rows = db.execute(
            select(AnnotationSubmission, GuidelineLabel)
            .join(
                latest_submission_numbers,
                and_(
                    AnnotationSubmission.task_id == latest_submission_numbers.c.task_id,
                    AnnotationSubmission.submission_number == latest_submission_numbers.c.latest_number,
                ),
            )
            .join(GuidelineLabel, GuidelineLabel.id == AnnotationSubmission.guideline_label_id)
        ).all()
        submissions_by_task = {
            submission.task_id: (submission, label)
            for submission, label in submission_rows
        }

    latest_decision_numbers = (
        select(
            Adjudication.project_record_id.label("project_record_id"),
            func.max(Adjudication.decision_number).label("latest_number"),
        )
        .where(Adjudication.project_record_id.in_(project_record_ids))
        .group_by(Adjudication.project_record_id)
        .subquery()
    )
    decision_rows = db.execute(
        select(Adjudication, GuidelineLabel)
        .join(
            latest_decision_numbers,
            and_(
                Adjudication.project_record_id == latest_decision_numbers.c.project_record_id,
                Adjudication.decision_number == latest_decision_numbers.c.latest_number,
            ),
        )
        .join(GuidelineLabel, GuidelineLabel.id == Adjudication.guideline_label_id)
    ).all()
    decisions_by_record = {
        decision.project_record_id: (decision, label)
        for decision, label in decision_rows
    }

    items = []
    incomplete_pairs = 0
    for project_record, record in project_rows:
        tasks = tasks_by_record.get(project_record.id, [])
        if len(tasks) != 2 or any(task.status != "submitted" for task in tasks):
            incomplete_pairs += 1
            continue

        evidence = []
        valid_pair = True
        for task in tasks:
            submission_and_label = submissions_by_task.get(task.id)
            if submission_and_label is None:
                valid_pair = False
                break
            submission, label = submission_and_label
            if (
                submission.guideline_version_id != project.guideline_version_id
                or label.guideline_version_id != project.guideline_version_id
            ):
                valid_pair = False
                break
            evidence.append(
                AdjudicationEvidenceRead(
                    submission_id=submission.id,
                    label_key=label.label_key,
                    display_name=label.display_name,
                    confidence_score=submission.confidence_score,
                    rationale=submission.rationale,
                    submitted_at=submission.submitted_at,
                )
            )

        if not valid_pair or len(evidence) != 2:
            incomplete_pairs += 1
            continue

        decision_and_label = decisions_by_record.get(project_record.id)
        if queue_status == "pending" and decision_and_label is not None:
            continue
        if queue_status == "resolved" and decision_and_label is None:
            continue

        current_decision = None
        if decision_and_label is not None:
            decision, decision_label = decision_and_label
            current_decision = AdjudicationRead(
                id=decision.id,
                project_record_id=decision.project_record_id,
                adjudicator_id=decision.adjudicator_id,
                guideline_version_id=decision.guideline_version_id,
                guideline_label_id=decision.guideline_label_id,
                label_key=decision_label.label_key,
                display_name=decision_label.display_name,
                decision_number=decision.decision_number,
                rationale=decision.rationale,
                revision_reason=decision.revision_reason,
                supersedes_adjudication_id=decision.supersedes_adjudication_id,
                decided_at=decision.decided_at,
            )

        items.append(
            AdjudicationQueueItem(
                project_record_id=project_record.id,
                record_id=record.id,
                source_record_id=record.source_record_id,
                text=record.text_content,
                source_split=record.source_split,
                submissions=evidence,
                current_decision=current_decision,
            )
        )

    return AdjudicationQueueRead(
        project_id=project.id,
        project_status=project.status,
        eligible_records=len(items),
        incomplete_record_pairs=incomplete_pairs,
        items=items,
    )

@router.post(
    "/projects/{project_id}/records/{project_record_id}",
    response_model=AdjudicationDecisionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_adjudication(
    project_id: uuid.UUID,
    project_record_id: uuid.UUID,
    payload: AdjudicationCreate,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    project = _authorized_adjudicator(db, project_id, current_user)
    project_record = db.scalar(
        select(ProjectRecord).where(
            ProjectRecord.id == project_record_id,
            ProjectRecord.project_id == project_id,
        )
    )
    if project_record is None:
        raise HTTPException(status_code=404, detail="Project record not found.")

    tasks = list(db.scalars(
        select(AnnotationTask).where(AnnotationTask.project_record_id == project_record.id)
    ).all())
    if len(tasks) != 2 or any(task.status != "submitted" for task in tasks):
        raise HTTPException(status_code=409, detail="Both independent reviewer tasks must be submitted before adjudication.")

    submissions = []
    for task in tasks:
        submission = db.scalar(
            select(AnnotationSubmission)
            .where(AnnotationSubmission.task_id == task.id)
            .order_by(AnnotationSubmission.submission_number.desc())
            .limit(1)
        )
        if submission is None or submission.guideline_version_id != project.guideline_version_id:
            raise HTTPException(status_code=409, detail="Both submissions must use the project's pinned guideline version.")
        submissions.append(submission)

    label = db.scalar(
        select(GuidelineLabel).where(
            GuidelineLabel.guideline_version_id == project.guideline_version_id,
            GuidelineLabel.label_key == payload.label_key,
        )
    )
    if label is None:
        raise HTTPException(status_code=422, detail="The final label is not part of the project's pinned guideline version.")

    previous = _latest_decision(db, project_record.id)
    if previous is not None and not payload.revision_reason:
        raise HTTPException(status_code=422, detail="revision_reason is required when creating a new decision revision.")
    if previous is None and payload.revision_reason:
        raise HTTPException(status_code=422, detail="revision_reason is only valid when revising an existing decision.")

    decision = Adjudication(
        project_record_id=project_record.id,
        adjudicator_id=uuid.UUID(current_user.user_id),
        guideline_version_id=project.guideline_version_id,
        guideline_label_id=label.id,
        decision_number=(previous.decision_number + 1) if previous else 1,
        rationale=payload.rationale.strip(),
        revision_reason=payload.revision_reason.strip() if payload.revision_reason else None,
        supersedes_adjudication_id=previous.id if previous else None,
    )
    db.add(decision)
    try:
        db.flush()
        db.add(AuditEvent(
            actor_user_id=uuid.UUID(current_user.user_id),
            action="adjudication.created" if previous is None else "adjudication.revised",
            entity_type="adjudication",
            entity_id=decision.id,
            details={
                "project_id": str(project.id),
                "project_record_id": str(project_record.id),
                "decision_number": decision.decision_number,
                "label_key": label.label_key,
                "supersedes_adjudication_id": str(previous.id) if previous else None,
            },
        ))

        total_records = db.scalar(
            select(func.count()).select_from(ProjectRecord).where(ProjectRecord.project_id == project.id)
        ) or 0
        decided_records = db.scalar(
            select(func.count(func.distinct(Adjudication.project_record_id)))
            .join(ProjectRecord, ProjectRecord.id == Adjudication.project_record_id)
            .where(ProjectRecord.project_id == project.id)
        ) or 0
        if total_records > 0 and decided_records >= total_records:
            project.status = "completed"

        db.commit()
        db.refresh(decision)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="The adjudication could not be saved because of a database conflict.") from exc

    return _decision_read(db, decision)


@router.get("/projects/{project_id}/decisions", response_model=list[AdjudicationDecisionRead])
def list_adjudication_decisions(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    _authorized_adjudicator(db, project_id, current_user)
    decision_rows = db.execute(
        select(Adjudication, GuidelineLabel)
        .join(ProjectRecord, ProjectRecord.id == Adjudication.project_record_id)
        .join(GuidelineLabel, GuidelineLabel.id == Adjudication.guideline_label_id)
        .where(ProjectRecord.project_id == project_id)
        .order_by(Adjudication.project_record_id, Adjudication.decision_number)
    ).all()
    return [
        AdjudicationDecisionRead(
            id=decision.id,
            project_record_id=decision.project_record_id,
            label_key=label.label_key,
            display_name=label.display_name,
            decision_number=decision.decision_number,
            rationale=decision.rationale,
            revision_reason=decision.revision_reason,
            supersedes_adjudication_id=decision.supersedes_adjudication_id,
            adjudicator_id=decision.adjudicator_id,
            decided_at=decision.decided_at,
        )
        for decision, label in decision_rows
    ]
