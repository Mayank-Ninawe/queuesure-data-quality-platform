from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectLockRead(BaseModel):
    project_id: UUID
    status: str
    records_in_project: int
    expected_tasks: int
    submitted_tasks: int
    locked_at: datetime


class AdjudicationEvidenceRead(BaseModel):
    submission_id: UUID
    label_key: str
    display_name: str
    confidence_score: int | None
    rationale: str | None
    submitted_at: datetime


class AdjudicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_record_id: UUID
    adjudicator_id: UUID
    guideline_version_id: UUID
    guideline_label_id: UUID
    label_key: str
    display_name: str
    decision_number: int
    rationale: str
    revision_reason: str | None
    supersedes_adjudication_id: UUID | None
    decided_at: datetime


class AdjudicationQueueItem(BaseModel):
    project_record_id: UUID
    record_id: UUID
    source_record_id: str
    text: str
    source_split: str
    submissions: list[AdjudicationEvidenceRead]
    current_decision: AdjudicationRead | None


class AdjudicationQueueRead(BaseModel):
    project_id: UUID
    project_status: str
    eligible_records: int
    incomplete_record_pairs: int
    items: list[AdjudicationQueueItem]


class AdjudicationCreate(BaseModel):
    label_key: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_?.-]+$")
    rationale: str = Field(min_length=10, max_length=4000)
    revision_reason: str | None = Field(default=None, min_length=10, max_length=2000)


class AdjudicationDecisionRead(BaseModel):
    id: UUID
    project_record_id: UUID
    label_key: str
    display_name: str
    decision_number: int
    rationale: str
    revision_reason: str | None
    supersedes_adjudication_id: UUID | None
    adjudicator_id: UUID
    decided_at: datetime


class DatasetExportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_id: UUID
    dataset_version_id: UUID
    guideline_version_id: UUID
    requested_by: UUID
    format: str
    file_name: str
    record_count: int
    sha256: str
    manifest: dict
    created_at: datetime
