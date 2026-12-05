import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas.quality import AgreementRunRead, QualityCheckRunRead
from app.core.security import UserIdentity, get_current_user
from app.db.models import (
    AgreementRun,
    AnnotationProject,
    ProjectMember,
    QualityCheckRun,
)
from app.db.session import get_db
from app.services.quality_engine import build_agreement_report, build_quality_report

router = APIRouter(prefix="/quality/projects", tags=["Dataset Quality"])


def _authorized_project(
    db: Session,
    project_id: uuid.UUID,
    user: UserIdentity,
) -> AnnotationProject:
    project = db.get(AnnotationProject, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Annotation project not found.")

    member = db.get(
        ProjectMember,
        {"project_id": project_id, "user_id": uuid.UUID(user.user_id)},
    )
    if member is None or member.role not in {"admin", "adjudicator"}:
        raise HTTPException(
            status_code=403,
            detail="Project administrator or adjudicator access is required.",
        )
    if project.status == "draft":
        raise HTTPException(
            status_code=409,
            detail="Quality evaluation requires an assigned annotation project.",
        )
    return project


def _quality_read(run: QualityCheckRun) -> QualityCheckRunRead:
    return QualityCheckRunRead(
        id=run.id,
        project_id=run.project_id,
        overall_status=run.overall_status,
        checks=run.check_results,
        summary=run.summary,
        created_at=run.created_at,
    )


def _agreement_read(run: AgreementRun) -> AgreementRunRead:
    return AgreementRunRead(
        id=run.id,
        project_id=run.project_id,
        annotator_a_id=run.annotator_a_id,
        annotator_b_id=run.annotator_b_id,
        total_project_records=run.total_project_records,
        compared_records=run.compared_records,
        incomplete_pairs=run.incomplete_pairs,
        agreements=run.agreements,
        observed_agreement=run.observed_agreement,
        expected_agreement=run.expected_agreement,
        cohen_kappa=run.cohen_kappa,
        kappa_note=run.kappa_note,
        confusion_matrix=run.confusion_matrix,
        label_distribution=run.label_distribution,
        source_reference_alignment=run.source_reference_alignment,
        created_at=run.created_at,
    )


@router.post(
    "/{project_id}/checks",
    response_model=QualityCheckRunRead,
    status_code=status.HTTP_201_CREATED,
)
def run_quality_checks(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    project = _authorized_project(db, project_id, current_user)
    report = build_quality_report(db, project)
    run = QualityCheckRun(
        project_id=project.id,
        executed_by=uuid.UUID(current_user.user_id),
        overall_status=report["overall_status"],
        check_results=report["checks"],
        summary=report["summary"],
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return _quality_read(run)


@router.get("/{project_id}/checks", response_model=list[QualityCheckRunRead])
def list_quality_runs(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    _authorized_project(db, project_id, current_user)
    runs = db.scalars(
        select(QualityCheckRun)
        .where(QualityCheckRun.project_id == project_id)
        .order_by(QualityCheckRun.created_at.desc())
        .limit(25)
    ).all()
    return [_quality_read(run) for run in runs]


@router.post(
    "/{project_id}/agreement",
    response_model=AgreementRunRead,
    status_code=status.HTTP_201_CREATED,
)
def run_agreement_calculation(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    project = _authorized_project(db, project_id, current_user)
    try:
        report = build_agreement_report(db, project)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    run = AgreementRun(
        project_id=project.id,
        executed_by=uuid.UUID(current_user.user_id),
        annotator_a_id=report["annotator_a_id"],
        annotator_b_id=report["annotator_b_id"],
        total_project_records=report["total_project_records"],
        compared_records=report["compared_records"],
        incomplete_pairs=report["incomplete_pairs"],
        agreements=report["agreements"],
        observed_agreement=report["observed_agreement"],
        expected_agreement=report["expected_agreement"],
        cohen_kappa=report["cohen_kappa"],
        kappa_note=report["kappa_note"],
        confusion_matrix=report["confusion_matrix"],
        label_distribution=report["label_distribution"],
        source_reference_alignment=report["source_reference_alignment"],
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return _agreement_read(run)


@router.get("/{project_id}/agreement", response_model=list[AgreementRunRead])
def list_agreement_runs(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    _authorized_project(db, project_id, current_user)
    runs = db.scalars(
        select(AgreementRun)
        .where(AgreementRun.project_id == project_id)
        .order_by(AgreementRun.created_at.desc())
        .limit(25)
    ).all()
    return [_agreement_read(run) for run in runs]
