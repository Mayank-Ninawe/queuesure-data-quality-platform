import csv
import io
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas.datasets import (
    DatasetCreate,
    DatasetRead,
    DatasetVersionCreate,
    DatasetVersionRead,
    ImportResult,
    RecordPage,
    RecordRead,
)
from app.core.security import UserIdentity, get_current_user
from app.db.models import AuditEvent, Dataset, DatasetVersion, Record, RecordReferenceLabel, WorkspaceMember
from app.db.session import get_db
from app.services.workspace_access import (
    ensure_personal_workspace,
    require_dataset_access,
)


router = APIRouter(prefix="/datasets", tags=["Datasets"])
MAX_IMPORT_BYTES = 10 * 1024 * 1024
REQUIRED_COLUMNS = {
    "record_id",
    "text",
    "reference_intent",
    "source_split",
    "source_row_number",
}


def _get_dataset_or_404(db: Session, dataset_id: uuid.UUID) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset


def _get_version_or_404(
    db: Session, dataset_id: uuid.UUID, version_id: uuid.UUID
) -> DatasetVersion:
    version = db.scalar(
        select(DatasetVersion).where(
            DatasetVersion.id == version_id,
            DatasetVersion.dataset_id == dataset_id,
        )
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Dataset version not found.")
    return version


@router.get("", response_model=list[DatasetRead])
def list_datasets(
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    return list(db.scalars(
        select(Dataset)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Dataset.workspace_id)
        .where(WorkspaceMember.user_id == uuid.UUID(current_user.user_id))
        .order_by(Dataset.created_at.desc())
    ).all())


@router.post("", response_model=DatasetRead, status_code=status.HTTP_201_CREATED)
def create_dataset(
    payload: DatasetCreate,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    workspace = ensure_personal_workspace(db, current_user)
    dataset = Dataset(
        workspace_id=workspace.id,
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
        source_name=payload.source_name,
        source_url=str(payload.source_url) if payload.source_url else None,
        license_name=payload.license_name,
        attribution_text=payload.attribution_text,
        created_by=uuid.UUID(current_user.user_id),
    )
    db.add(dataset)
    try:
        db.flush()
        db.add(AuditEvent(
            actor_user_id=uuid.UUID(current_user.user_id),
            action="dataset.created",
            entity_type="dataset",
            entity_id=dataset.id,
            details={"slug": dataset.slug, "source_name": dataset.source_name},
        ))
        db.commit()
        db.refresh(dataset)
        return dataset
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A dataset with this slug already exists.")


@router.get("/{dataset_id}/versions", response_model=list[DatasetVersionRead])
def list_dataset_versions(
    dataset_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    require_dataset_access(db, dataset_id, current_user.user_id)
    return list(db.scalars(
        select(DatasetVersion)
        .where(DatasetVersion.dataset_id == dataset_id)
        .order_by(DatasetVersion.created_at.desc())
    ).all())


@router.post(
    "/{dataset_id}/versions",
    response_model=DatasetVersionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_dataset_version(
    dataset_id: uuid.UUID,
    payload: DatasetVersionCreate,
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    require_dataset_access(db, dataset_id, current_user.user_id, allowed_roles={"owner", "admin"})
    version = DatasetVersion(
        dataset_id=dataset_id,
        version_tag=payload.version_tag,
        notes=payload.notes,
        created_by=uuid.UUID(current_user.user_id),
    )
    db.add(version)
    try:
        db.flush()
        db.add(AuditEvent(
            actor_user_id=uuid.UUID(current_user.user_id),
            action="dataset_version.created",
            entity_type="dataset_version",
            entity_id=version.id,
            details={"dataset_id": str(dataset_id), "version_tag": version.version_tag},
        ))
        db.commit()
        db.refresh(version)
        return version
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This dataset version tag already exists.")


@router.post(
    "/{dataset_id}/versions/{version_id}/records/import",
    response_model=ImportResult,
    status_code=status.HTTP_201_CREATED,
)
async def import_records(
    dataset_id: uuid.UUID,
    version_id: uuid.UUID,
    file: Annotated[UploadFile, File(description="Prepared pilot_sample.csv")],
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    dataset = require_dataset_access(db, dataset_id, current_user.user_id, allowed_roles={"owner", "admin"})
    version = _get_version_or_404(db, dataset_id, version_id)

    if version.status != "draft" or version.record_count != 0:
        raise HTTPException(status_code=409, detail="Only an empty draft version can receive an import.")

    raw = await file.read(MAX_IMPORT_BYTES + 1)
    if len(raw) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="CSV exceeds the 10 MB import limit.")

    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="CSV must be UTF-8 encoded.")

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise HTTPException(status_code=422, detail="CSV is empty or has no header row.")
    missing = REQUIRED_COLUMNS - set(reader.fieldnames)
    if missing:
        raise HTTPException(status_code=422, detail=f"CSV is missing columns: {', '.join(sorted(missing))}.")

    prepared = []
    seen_ids = set()
    seen_rows = set()
    for line_number, row in enumerate(reader, start=2):
        record_id = (row.get("record_id") or "").strip()
        text_value = (row.get("text") or "").strip()
        label = (row.get("reference_intent") or "").strip()
        split = (row.get("source_split") or "").strip().lower()
        try:
            source_row_number = int(row.get("source_row_number", ""))
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail=f"Invalid source_row_number on CSV line {line_number}.")

        if not record_id or not text_value or not label:
            raise HTTPException(status_code=422, detail=f"Blank required value on CSV line {line_number}.")
        if split not in {"train", "validation", "test"}:
            raise HTTPException(status_code=422, detail=f"Invalid source_split on CSV line {line_number}.")
        if source_row_number <= 0:
            raise HTTPException(status_code=422, detail=f"source_row_number must be positive on CSV line {line_number}.")
        if record_id in seen_ids or source_row_number in seen_rows:
            raise HTTPException(status_code=422, detail=f"Duplicate record_id or source_row_number on CSV line {line_number}.")

        seen_ids.add(record_id)
        seen_rows.add(source_row_number)
        prepared.append({
            "record_id": record_id,
            "text": text_value,
            "reference_intent": label,
            "source_split": split,
            "source_row_number": source_row_number,
        })

    if not prepared:
        raise HTTPException(status_code=422, detail="CSV contains no data rows.")

    # The dedicated BANKING77 pilot version must preserve its documented design.
    if dataset.slug == "banking77" and version.version_tag.startswith("pilot-"):
        distribution = Counter(item["reference_intent"] for item in prepared)
        if len(prepared) != 385 or len(distribution) != 77 or any(count != 5 for count in distribution.values()):
            raise HTTPException(status_code=422, detail="BANKING77 pilot must contain 385 rows: exactly 5 for each of 77 intents.")
        if any(item["source_split"] != "train" for item in prepared):
            raise HTTPException(status_code=422, detail="BANKING77 pilot records must come exclusively from the train split.")

    record_objects = []
    reference_objects = []
    for item in prepared:
        record = Record(
            dataset_version_id=version.id,
            source_record_id=item["record_id"],
            text_content=item["text"],
            source_split=item["source_split"],
            source_row_number=item["source_row_number"],
        )
        record_objects.append(record)

    try:
        db.add_all(record_objects)
        db.flush()
        for record, item in zip(record_objects, prepared):
            reference_objects.append(RecordReferenceLabel(
                record_id=record.id,
                reference_intent=item["reference_intent"],
                reference_source=dataset.source_name,
            ))
        db.add_all(reference_objects)

        distribution = Counter(item["reference_intent"] for item in prepared)
        version.record_count = len(prepared)
        version.intent_count = len(distribution)
        version.status = "imported"
        version.imported_at = datetime.now(timezone.utc)

        db.add(AuditEvent(
            actor_user_id=uuid.UUID(current_user.user_id),
            action="dataset_version.records_imported",
            entity_type="dataset_version",
            entity_id=version.id,
            details={"record_count": len(prepared), "intent_count": len(distribution), "filename": file.filename},
        ))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Import conflicts with existing dataset records.")
    except Exception:
        db.rollback()
        raise

    return ImportResult(
        dataset_version_id=version.id,
        status=version.status,
        imported_count=len(prepared),
        intent_count=len(distribution),
    )


@router.get(
    "/{dataset_id}/versions/{version_id}/records",
    response_model=RecordPage,
)
def list_records(
    dataset_id: uuid.UUID,
    version_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    require_dataset_access(db, dataset_id, current_user.user_id)
    _get_version_or_404(db, dataset_id, version_id)
    total = db.scalar(
        select(func.count()).select_from(Record).where(Record.dataset_version_id == version_id)
    ) or 0
    records = db.scalars(
        select(Record)
        .where(Record.dataset_version_id == version_id)
        .order_by(Record.source_row_number)
        .limit(limit)
        .offset(offset)
    ).all()

    # Reference labels are intentionally not selected or serialized here.
    items = [RecordRead(
        id=record.id,
        source_record_id=record.source_record_id,
        text=record.text_content,
        source_split=record.source_split,
        source_row_number=record.source_row_number,
    ) for record in records]
    return RecordPage(total=total, limit=limit, offset=offset, items=items)
