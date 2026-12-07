import csv
import hashlib
import io
import uuid
from collections import Counter
from datetime import datetime, timezone
from app.services.workspace_access import require_project_access
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas.governance import DatasetExportRead, ProjectLockRead
from app.core.security import UserIdentity, get_current_user
from app.db.models import (
    Adjudication,
    AnnotationProject,
    AnnotationTask,
    AuditEvent,
    Dataset,
    DatasetExport,
    DatasetVersion,
    GuidelineLabel,
    GuidelineVersion,
    ProjectRecord,
    Record,
)
from app.db.session import get_db

router = APIRouter(prefix="/governance", tags=["Dataset Governance"])

# QueueSure optimized governance export: batched record and decision reads.


def _project_and_role(
    db: Session,
    project_id: uuid.UUID,
    user: UserIdentity,
) -> tuple[AnnotationProject, str | None]:
    project, _, project_role = require_project_access(
        db,
        project_id,
        user.user_id,
        allowed_project_roles={"admin", "annotator", "adjudicator"},
    )

    return project, project_role


@router.post(
    "/projects/{project_id}/lock",
    response_model=ProjectLockRead,
)
def lock_annotation_project(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    project, role = _project_and_role(db, project_id, current_user)
    if role != "admin":
        raise HTTPException(status_code=403, detail="Project administrator access is required to lock submissions.")
    if project.status != "active":
        raise HTTPException(status_code=409, detail="Only an active project can be locked.")

    records_count = db.scalar(
        select(func.count()).select_from(ProjectRecord).where(ProjectRecord.project_id == project_id)
    ) or 0
    task_counts = db.execute(
        select(AnnotationTask.status, func.count())
        .join(ProjectRecord, ProjectRecord.id == AnnotationTask.project_record_id)
        .where(ProjectRecord.project_id == project_id)
        .group_by(AnnotationTask.status)
    ).all()
    counts = {name: int(count) for name, count in task_counts}
    total_tasks = sum(counts.values())
    submitted_tasks = counts.get("submitted", 0)
    expected_tasks = records_count * 2

    if records_count == 0:
        raise HTTPException(status_code=409, detail="A project with no assigned records cannot be locked.")
    if total_tasks != expected_tasks:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "The project must have exactly two reviewer tasks per project record.",
                "records_in_project": records_count,
                "expected_tasks": expected_tasks,
                "actual_tasks": total_tasks,
            },
        )
    if submitted_tasks != total_tasks:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "All independent annotation tasks must be submitted before locking.",
                "total_tasks": total_tasks,
                "submitted_tasks": submitted_tasks,
                "pending_tasks": total_tasks - submitted_tasks,
            },
        )

    project.status = "locked"
    db.add(AuditEvent(
        actor_user_id=uuid.UUID(current_user.user_id),
        action="annotation_project.locked",
        entity_type="annotation_project",
        entity_id=project.id,
        details={
            "records_in_project": records_count,
            "expected_tasks": expected_tasks,
            "submitted_tasks": submitted_tasks,
        },
    ))
    db.commit()
    db.refresh(project)

    return ProjectLockRead(
        project_id=project.id,
        status=project.status,
        records_in_project=records_count,
        expected_tasks=expected_tasks,
        submitted_tasks=submitted_tasks,
        locked_at=datetime.now(timezone.utc),
    )


@router.get("/projects/{project_id}/exports", response_model=list[DatasetExportRead])
def list_dataset_exports(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    _, role = _project_and_role(db, project_id, current_user)
    if role not in {"admin", "adjudicator"}:
        raise HTTPException(status_code=403, detail="Project administrator or adjudicator access is required.")
    return list(db.scalars(
        select(DatasetExport)
        .where(DatasetExport.project_id == project_id)
        .order_by(DatasetExport.created_at.desc())
        .limit(50)
    ).all())


@router.post("/projects/{project_id}/exports", status_code=status.HTTP_200_OK)
def export_adjudicated_dataset(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    """Create a governed export with batched reads for project-scale datasets."""
    project, role = _project_and_role(db, project_id, current_user)
    if role not in {"admin", "adjudicator"}:
        raise HTTPException(status_code=403, detail="Project administrator or adjudicator access is required.")
    if project.status != "completed":
        raise HTTPException(status_code=409, detail="The project must be completed before an adjudicated dataset can be exported.")

    dataset_version = db.get(DatasetVersion, project.dataset_version_id)
    guideline_version = db.get(GuidelineVersion, project.guideline_version_id)
    dataset = db.get(Dataset, dataset_version.dataset_id) if dataset_version else None
    if dataset_version is None or guideline_version is None or dataset is None:
        raise HTTPException(status_code=409, detail="Pinned dataset or guideline metadata is unavailable.")

    project_rows = db.execute(
        select(ProjectRecord, Record)
        .join(Record, Record.id == ProjectRecord.record_id)
        .where(ProjectRecord.project_id == project_id)
        .order_by(ProjectRecord.created_at, ProjectRecord.id)
    ).all()
    if not project_rows:
        raise HTTPException(status_code=409, detail="The project contains no records to export.")

    project_record_ids = [project_record.id for project_record, _record in project_rows]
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

    fieldnames = [
        "record_id",
        "source_record_id",
        "text",
        "final_label",
        "source_split",
        "source_row_number",
        "dataset_slug",
        "dataset_version",
        "guideline_version",
        "project_id",
        "adjudication_id",
        "decision_number",
        "adjudicator_id",
        "adjudicated_at",
        "adjudication_rationale",
    ]
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    split_counts: Counter[str] = Counter()

    for project_record, record in project_rows:
        decision_and_label = decisions_by_record.get(project_record.id)
        if decision_and_label is None:
            raise HTTPException(status_code=409, detail="Every project record must have a final adjudication before export.")
        decision, label = decision_and_label
        if decision.guideline_version_id != project.guideline_version_id or label.guideline_version_id != project.guideline_version_id:
            raise HTTPException(status_code=409, detail="An adjudication references an invalid guideline label.")

        split_counts[record.source_split] += 1
        writer.writerow({
            "record_id": str(record.id),
            "source_record_id": record.source_record_id,
            "text": record.text_content,
            "final_label": label.label_key,
            "source_split": record.source_split,
            "source_row_number": record.source_row_number,
            "dataset_slug": dataset.slug,
            "dataset_version": dataset_version.version_tag,
            "guideline_version": guideline_version.version_tag,
            "project_id": str(project.id),
            "adjudication_id": str(decision.id),
            "decision_number": decision.decision_number,
            "adjudicator_id": str(decision.adjudicator_id),
            "adjudicated_at": decision.decided_at.isoformat(),
            "adjudication_rationale": decision.rationale,
        })

    content = output.getvalue()
    content_bytes = content.encode("utf-8")
    digest = hashlib.sha256(content_bytes).hexdigest()
    file_name = f"queuesure-{dataset.slug}-{dataset_version.version_tag}-adjudicated.csv"
    manifest = {
        "project_id": str(project.id),
        "dataset_id": str(dataset.id),
        "dataset_slug": dataset.slug,
        "dataset_version_id": str(dataset_version.id),
        "dataset_version_tag": dataset_version.version_tag,
        "guideline_version_id": str(guideline_version.id),
        "guideline_version_tag": guideline_version.version_tag,
        "record_count": len(project_rows),
        "source_split_counts": dict(sorted(split_counts.items())),
        "format": "csv",
        "sha256": digest,
        "reference_labels_included": False,
        "label_column": "final_label",
        "label_semantics": "Latest append-only adjudication decision",
    }

    export = DatasetExport(
        project_id=project.id,
        dataset_version_id=dataset_version.id,
        guideline_version_id=guideline_version.id,
        requested_by=uuid.UUID(current_user.user_id),
        format="csv",
        file_name=file_name,
        record_count=len(project_rows),
        sha256=digest,
        manifest=manifest,
    )
    db.add(export)
    db.flush()
    db.add(AuditEvent(
        actor_user_id=uuid.UUID(current_user.user_id),
        action="dataset_export.created",
        entity_type="dataset_export",
        entity_id=export.id,
        details={"project_id": str(project.id), "record_count": len(project_rows), "sha256": digest},
    ))
    try:
        db.commit()
        db.refresh(export)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Could not create export history due to a database conflict.") from exc

    return Response(
        content=content_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{file_name}"',
            "X-QueueSure-Export-ID": str(export.id),
            "X-Content-SHA256": digest,
            "X-QueueSure-Record-Count": str(len(project_rows)),
        },
    )
