import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas.annotation import (
    AssignmentCreate,
    AssignmentResult,
    ProjectCreate,
    ProjectMemberCreate,
    ProjectProgress,
    ProjectRead,
)
from app.core.security import UserIdentity, get_current_user
from app.db.models import (
    AnnotationProject,
    AnnotationTask,
    AuditEvent,
    Dataset,
    DatasetVersion,
    GuidelineVersion,
    ProjectMember,
    ProjectRecord,
    Record,
    WorkspaceMember,
)
from app.db.session import get_db
from app.services.workspace_access import (
    require_dataset_access,
    require_project_access,
)

router = APIRouter(prefix="/projects", tags=["Annotation Projects"])


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    dataset_version = db.get(DatasetVersion, payload.dataset_version_id)
    if dataset_version is None:
        raise HTTPException(status_code=404, detail="Dataset version not found.")
    require_dataset_access(
        db,
        dataset_version.dataset_id,
        current_user.user_id,
        allowed_roles={"owner", "admin"},
    )
    if dataset_version.status != "imported":
        raise HTTPException(status_code=409, detail="An imported dataset version is required.")

    guideline = db.get(GuidelineVersion, payload.guideline_version_id)
    if guideline is None:
        raise HTTPException(status_code=404, detail="Guideline version not found.")
    require_dataset_access(
        db,
        guideline.dataset_id,
        current_user.user_id,
        allowed_roles={"owner", "admin"},
    )
    if guideline.status != "published":
        raise HTTPException(status_code=409, detail="A published guideline version is required.")
    if guideline.dataset_id != dataset_version.dataset_id:
        raise HTTPException(status_code=422, detail="The dataset and guideline versions must belong to the same dataset.")

    project = AnnotationProject(
        dataset_version_id=dataset_version.id,
        guideline_version_id=guideline.id,
        name=payload.name,
        status="draft",
        created_by=uuid.UUID(current_user.user_id),
    )
    db.add(project)
    try:
        db.flush()
        db.add(ProjectMember(
            project_id=project.id,
            user_id=uuid.UUID(current_user.user_id),
            role="admin",
            added_by=uuid.UUID(current_user.user_id),
        ))
        db.add(AuditEvent(
            actor_user_id=uuid.UUID(current_user.user_id),
            action="annotation_project.created",
            entity_type="annotation_project",
            entity_id=project.id,
            details={"dataset_version_id": str(dataset_version.id), "guideline_version_id": str(guideline.id)},
        ))
        db.commit()
        db.refresh(project)
        return project
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Could not create annotation project due to a database conflict.")


@router.get("", response_model=list[ProjectRead])
def list_projects(
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    user_id = uuid.UUID(current_user.user_id)
    return list(db.scalars(
        select(AnnotationProject)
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
        .where(WorkspaceMember.user_id == user_id)
        .distinct()
        .order_by(AnnotationProject.created_at.desc())
    ).all())


@router.post("/{project_id}/members", status_code=status.HTTP_201_CREATED)
def add_project_member(
    project_id: uuid.UUID,
    payload: ProjectMemberCreate,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    project, _, _ = require_project_access(
        db,
        project_id,
        current_user.user_id,
        allowed_workspace_roles={"owner", "admin"},
    )
    if project.status not in {"draft", "active", "locked"}:
        raise HTTPException(
            status_code=409,
            detail="Cannot add members to this project."
        )

    if project.status in {"active", "locked"} and payload.role != "adjudicator":
        raise HTTPException(
            status_code=409,
            detail="Only adjudicators can be added after assignments are created."
        )
    if payload.user_id == uuid.UUID(current_user.user_id):
        raise HTTPException(status_code=422, detail="The project administrator cannot also be an annotator or adjudicator in this pilot.")

    dataset_version = db.get(
        DatasetVersion,
        project.dataset_version_id,
    )
    dataset = db.get(Dataset, dataset_version.dataset_id)
    workspace_member = db.get(
        WorkspaceMember,
        {
            "workspace_id": dataset.workspace_id,
            "user_id": payload.user_id,
        },
    )
    if workspace_member is None:
        db.add(WorkspaceMember(
            workspace_id=dataset.workspace_id,
            user_id=payload.user_id,
            role="member",
            invited_by=uuid.UUID(current_user.user_id),
        ))
        db.flush()

    member = ProjectMember(
        project_id=project.id,
        user_id=payload.user_id,
        role=payload.role,
        added_by=uuid.UUID(current_user.user_id),
    )
    db.add(member)
    try:
        db.add(AuditEvent(
            actor_user_id=uuid.UUID(current_user.user_id),
            action="annotation_project.member_added",
            entity_type="annotation_project",
            entity_id=project.id,
            details={"member_user_id": str(payload.user_id), "role": payload.role},
        ))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This user is already a member of the project.")
    return {"project_id": str(project.id), "user_id": str(payload.user_id), "role": payload.role}


@router.post("/{project_id}/assignments", response_model=AssignmentResult)
def create_assignments(
    project_id: uuid.UUID,
    payload: AssignmentCreate,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    project, _, _ = require_project_access(
        db,
        project_id,
        current_user.user_id,
        allowed_workspace_roles={"owner", "admin"},
    )
    if project.status != "draft":
        raise HTTPException(status_code=409, detail="Assignments can only be created for a draft project.")

    for annotator_id in payload.annotator_ids:
        member = db.get(ProjectMember, {"project_id": project.id, "user_id": annotator_id})
        if member is None or member.role != "annotator":
            raise HTTPException(status_code=422, detail=f"User {annotator_id} is not an annotator member of this project.")

    record_query = select(Record).where(Record.dataset_version_id == project.dataset_version_id)
    if payload.record_ids is not None:
        record_query = record_query.where(Record.id.in_(payload.record_ids))
    records = list(db.scalars(record_query.order_by(Record.source_row_number)).all())

    if not records:
        raise HTTPException(status_code=422, detail="No records are available for assignment.")
    if payload.record_ids is not None and len(records) != len(payload.record_ids):
        raise HTTPException(status_code=422, detail="One or more record IDs do not belong to the project's dataset version.")

    project_records = [ProjectRecord(project_id=project.id, record_id=record.id) for record in records]
    db.add_all(project_records)
    try:
        db.flush()
        tasks = [
            AnnotationTask(
                project_record_id=project_record.id,
                annotator_id=annotator_id,
                assigned_by=uuid.UUID(current_user.user_id),
                status="assigned",
            )
            for project_record in project_records
            for annotator_id in payload.annotator_ids
        ]
        db.add_all(tasks)
        project.status = "active"
        project.activated_at = datetime.now(timezone.utc)
        db.add(AuditEvent(
            actor_user_id=uuid.UUID(current_user.user_id),
            action="annotation_project.assignments_created",
            entity_type="annotation_project",
            entity_id=project.id,
            details={"records_assigned": len(records), "annotator_ids": [str(value) for value in payload.annotator_ids], "tasks_created": len(tasks)},
        ))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Assignment creation conflicted with existing project data.")

    return AssignmentResult(
        project_id=project.id,
        status="active",
        records_assigned=len(records),
        annotator_count=2,
        tasks_created=len(tasks),
    )


@router.get("/{project_id}/progress", response_model=ProjectProgress)
def project_progress(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    project, workspace_role, project_role = require_project_access(
        db,
        project_id,
        current_user.user_id,
    )
    if (
        workspace_role not in {"owner", "admin"}
        and project_role not in {"admin", "adjudicator"}
    ):
        raise HTTPException(status_code=403, detail="Project administrator or adjudicator access is required.")

    record_count = db.scalar(
        select(func.count()).select_from(ProjectRecord).where(ProjectRecord.project_id == project.id)
    ) or 0
    status_counts = {row[0]: row[1] for row in db.execute(
        select(AnnotationTask.status, func.count())
        .join(ProjectRecord, ProjectRecord.id == AnnotationTask.project_record_id)
        .where(ProjectRecord.project_id == project.id)
        .group_by(AnnotationTask.status)
    ).all()}
    return ProjectProgress(
        project_id=project.id,
        project_status=project.status,
        records_in_project=record_count,
        total_tasks=sum(status_counts.values()),
        assigned=status_counts.get("assigned", 0),
        in_progress=status_counts.get("in_progress", 0),
        submitted=status_counts.get("submitted", 0),
        cancelled=status_counts.get("cancelled", 0),
    )
