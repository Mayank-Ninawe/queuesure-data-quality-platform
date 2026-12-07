import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas.annotation import (
    AnnotationSubmit,
    GuidelineForTask,
    GuidelineLabelRead,
    SubmissionRead,
    TaskDetail,
    TaskSummary,
)
from app.core.security import UserIdentity, get_current_user
from app.db.models import (
    AnnotationSubmission,
    AnnotationTask,
    AnnotationProject,
    AuditEvent,
    Dataset,
    DatasetVersion,
    GuidelineLabel,
    GuidelineVersion,
    ProjectMember,
    ProjectRecord,
    Record,
    WorkspaceMember,
)
from app.db.session import get_db

router = APIRouter(prefix="/annotation/tasks", tags=["Annotation Tasks"])


def _get_owned_task(
    db: Session,
    task_id: uuid.UUID,
    user_id: str,
) -> AnnotationTask:
    user_uuid = uuid.UUID(user_id)
    task = db.scalar(
        select(AnnotationTask)
        .join(
            ProjectRecord,
            ProjectRecord.id == AnnotationTask.project_record_id,
        )
        .join(
            AnnotationProject,
            AnnotationProject.id == ProjectRecord.project_id,
        )
        .join(
            DatasetVersion,
            DatasetVersion.id == AnnotationProject.dataset_version_id,
        )
        .join(
            Dataset,
            Dataset.id == DatasetVersion.dataset_id,
        )
        .join(
            WorkspaceMember,
            WorkspaceMember.workspace_id == Dataset.workspace_id,
        )
        .join(
            ProjectMember,
            and_(
                ProjectMember.project_id == AnnotationProject.id,
                ProjectMember.user_id == AnnotationTask.annotator_id,
            ),
        )
        .where(
            AnnotationTask.id == task_id,
            AnnotationTask.annotator_id == user_uuid,
            WorkspaceMember.user_id == user_uuid,
            ProjectMember.role == "annotator",
        )
    )
    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Annotation task not found.",
        )
    return task


def _task_context(db: Session, task: AnnotationTask):
    project_record = db.get(ProjectRecord, task.project_record_id)
    record = db.get(Record, project_record.record_id)
    project = db.get(AnnotationProject, project_record.project_id)
    guideline = db.get(GuidelineVersion, project.guideline_version_id)
    labels = list(db.scalars(
        select(GuidelineLabel)
        .where(GuidelineLabel.guideline_version_id == guideline.id)
        .order_by(GuidelineLabel.label_key)
    ).all())
    return project_record, record, project, guideline, labels


@router.get("", response_model=list[TaskSummary])
def list_my_tasks(
    task_status: str | None = Query(default=None, alias="status", pattern=r"^(assigned|in_progress|submitted|cancelled)$"),
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    user_uuid = uuid.UUID(current_user.user_id)
    query = (
        select(AnnotationTask, ProjectRecord, Record, AnnotationProject)
        .join(
            ProjectRecord,
            ProjectRecord.id == AnnotationTask.project_record_id,
        )
        .join(
            Record,
            Record.id == ProjectRecord.record_id,
        )
        .join(
            AnnotationProject,
            AnnotationProject.id == ProjectRecord.project_id,
        )
        .join(
            DatasetVersion,
            DatasetVersion.id == AnnotationProject.dataset_version_id,
        )
        .join(
            Dataset,
            Dataset.id == DatasetVersion.dataset_id,
        )
        .join(
            WorkspaceMember,
            WorkspaceMember.workspace_id == Dataset.workspace_id,
        )
        .join(
            ProjectMember,
            and_(
                ProjectMember.project_id == AnnotationProject.id,
                ProjectMember.user_id == AnnotationTask.annotator_id,
            ),
        )
        .where(
            AnnotationTask.annotator_id == user_uuid,
            WorkspaceMember.user_id == user_uuid,
            ProjectMember.role == "annotator",
        )
    )
    if task_status:
        query = query.where(AnnotationTask.status == task_status)
    rows = db.execute(query.order_by(AnnotationTask.assigned_at)).all()
    return [
        TaskSummary(
            task_id=task.id,
            project_id=project.id,
            project_name=project.name,
            source_record_id=record.source_record_id,
            source_split=record.source_split,
            status=task.status,
            assigned_at=task.assigned_at,
        )
        for task, project_record, record, project in rows
    ]


@router.get("/{task_id}", response_model=TaskDetail)
def get_my_task(
    task_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    task = _get_owned_task(db, task_id, current_user.user_id)
    _, record, project, guideline, labels = _task_context(db, task)
    if project.status != "active":
        raise HTTPException(status_code=409, detail="This annotation project is not accepting submissions.")
    return TaskDetail(
        task_id=task.id,
        project_id=project.id,
        project_name=project.name,
        record_id=record.id,
        source_record_id=record.source_record_id,
        text=record.text_content,
        source_split=record.source_split,
        status=task.status,
        guideline=GuidelineForTask(
            version_tag=guideline.version_tag,
            title=guideline.title,
            instructions=guideline.instructions,
            labels=[GuidelineLabelRead.model_validate(label) for label in labels],
        ),
    )


@router.post("/{task_id}/start", response_model=TaskSummary)
def start_task(
    task_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    task = _get_owned_task(db, task_id, current_user.user_id)
    _, record, project, _, _ = _task_context(db, task)
    if project.status != "active":
        raise HTTPException(status_code=409, detail="This annotation project is not active.")
    if task.status == "submitted":
        raise HTTPException(status_code=409, detail="This task has already been submitted.")
    if task.status == "cancelled":
        raise HTTPException(status_code=409, detail="This task has been cancelled.")
    if task.status == "assigned":
        task.status = "in_progress"
        task.started_at = datetime.now(timezone.utc)
        db.add(AuditEvent(
            actor_user_id=uuid.UUID(current_user.user_id),
            action="annotation_task.started",
            entity_type="annotation_task",
            entity_id=task.id,
            details={"project_id": str(project.id)},
        ))
        db.commit()
        db.refresh(task)
    return TaskSummary(
        task_id=task.id,
        project_id=project.id,
        project_name=project.name,
        source_record_id=record.source_record_id,
        source_split=record.source_split,
        status=task.status,
        assigned_at=task.assigned_at,
    )


@router.post("/{task_id}/submit", response_model=SubmissionRead, status_code=status.HTTP_201_CREATED)
def submit_annotation(
    task_id: uuid.UUID,
    payload: AnnotationSubmit,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    task = _get_owned_task(db, task_id, current_user.user_id)
    _, _, project, guideline, _ = _task_context(db, task)

    if project.status != "active":
        raise HTTPException(status_code=409, detail="This annotation project is not accepting submissions.")
    if task.status not in {"assigned", "in_progress"}:
        raise HTTPException(status_code=409, detail="This task is not available for submission.")

    label = db.scalar(
        select(GuidelineLabel).where(
            GuidelineLabel.guideline_version_id == guideline.id,
            GuidelineLabel.label_key == payload.label_key,
        )
    )
    if label is None:
        raise HTTPException(status_code=422, detail="The selected label is not part of this project's guideline version.")

    submission = AnnotationSubmission(
        task_id=task.id,
        annotator_id=uuid.UUID(current_user.user_id),
        submission_number=1,
        guideline_version_id=guideline.id,
        guideline_label_id=label.id,
        confidence_score=payload.confidence_score,
        rationale=payload.rationale,
    )
    task.status = "submitted"
    task.submitted_at = datetime.now(timezone.utc)
    db.add(submission)
    db.add(AuditEvent(
        actor_user_id=uuid.UUID(current_user.user_id),
        action="annotation_submission.created",
        entity_type="annotation_task",
        entity_id=task.id,
        details={"project_id": str(project.id), "submission_number": 1},
    ))
    try:
        db.commit()
        db.refresh(submission)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This task already has a submission.")

    return SubmissionRead(
        id=submission.id,
        task_id=submission.task_id,
        submission_number=submission.submission_number,
        status="submitted",
        submitted_at=submission.submitted_at,
    )
