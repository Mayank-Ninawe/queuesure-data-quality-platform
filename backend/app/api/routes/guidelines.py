import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas.annotation import GuidelineCreate, GuidelineRead
from app.core.security import UserIdentity, get_current_user
from app.db.models import AuditEvent, Dataset, GuidelineLabel, GuidelineVersion
from app.db.session import get_db
from app.services.workspace_access import require_dataset_access

router = APIRouter(prefix="/guidelines", tags=["Guidelines"])


@router.post("", response_model=GuidelineRead, status_code=status.HTTP_201_CREATED)
def create_guideline(
    payload: GuidelineCreate,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    dataset = require_dataset_access(
        db, payload.dataset_id, current_user.user_id, allowed_roles={"owner", "admin"}
    )

    guideline = GuidelineVersion(
        dataset_id=payload.dataset_id,
        version_tag=payload.version_tag,
        title=payload.title,
        instructions=payload.instructions,
        status="draft",
        created_by=uuid.UUID(current_user.user_id),
    )
    db.add(guideline)
    try:
        db.flush()
        labels = [
            GuidelineLabel(
                guideline_version_id=guideline.id,
                label_key=item.label_key,
                display_name=item.display_name,
                definition=item.definition,
                examples=item.examples,
                exclusions=item.exclusions,
                edge_cases=item.edge_cases,
            )
            for item in payload.labels
        ]
        db.add_all(labels)
        db.add(AuditEvent(
            actor_user_id=uuid.UUID(current_user.user_id),
            action="guideline.created",
            entity_type="guideline_version",
            entity_id=guideline.id,
            details={"dataset_id": str(payload.dataset_id), "version_tag": payload.version_tag, "label_count": len(labels)},
        ))
        db.commit()
        db.refresh(guideline)
        guideline.labels = list(db.scalars(
            select(GuidelineLabel)
            .where(GuidelineLabel.guideline_version_id == guideline.id)
            .order_by(GuidelineLabel.label_key)
        ).all())
        return guideline
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This guideline version tag already exists for the dataset.")


@router.get("/{guideline_id}", response_model=GuidelineRead)
def get_guideline(
    guideline_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    guideline = db.get(GuidelineVersion, guideline_id)
    if guideline is None:
        raise HTTPException(status_code=404, detail="Guideline version not found.")
    require_dataset_access(db, guideline.dataset_id, current_user.user_id)
    guideline.labels = list(db.scalars(
        select(GuidelineLabel)
        .where(GuidelineLabel.guideline_version_id == guideline.id)
        .order_by(GuidelineLabel.label_key)
    ).all())
    return guideline


@router.post("/{guideline_id}/publish", response_model=GuidelineRead)
def publish_guideline(
    guideline_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    guideline = db.get(GuidelineVersion, guideline_id)
    if guideline is None:
        raise HTTPException(status_code=404, detail="Guideline version not found.")
    require_dataset_access(db, guideline.dataset_id, current_user.user_id, allowed_roles={"owner", "admin"})
    if guideline.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft guidelines can be published.")

    labels = list(db.scalars(
        select(GuidelineLabel).where(GuidelineLabel.guideline_version_id == guideline.id)
    ).all())
    if len(labels) < 2 or any(not label.definition.strip() or not label.examples for label in labels):
        raise HTTPException(status_code=422, detail="Every guideline must have at least two labels, a definition and one example per label.")

    guideline.status = "published"
    guideline.published_at = datetime.now(timezone.utc)
    db.add(AuditEvent(
        actor_user_id=uuid.UUID(current_user.user_id),
        action="guideline.published",
        entity_type="guideline_version",
        entity_id=guideline.id,
        details={"label_count": len(labels)},
    ))
    db.commit()
    db.refresh(guideline)
    guideline.labels = sorted(labels, key=lambda item: item.label_key)
    return guideline
