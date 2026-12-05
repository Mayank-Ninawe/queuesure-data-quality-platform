from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class QualityCheckItem(BaseModel):
    key: str
    status: Literal["pass", "warning", "fail", "info"]
    observed: dict[str, Any]
    message: str


class QualityCheckRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    overall_status: Literal["pass", "warning", "fail"]
    checks: list[QualityCheckItem]
    summary: dict[str, Any]
    created_at: datetime


class AgreementRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    annotator_a_id: UUID
    annotator_b_id: UUID
    total_project_records: int
    compared_records: int
    incomplete_pairs: int
    agreements: int
    observed_agreement: float | None
    expected_agreement: float | None
    cohen_kappa: float | None
    kappa_note: str | None
    confusion_matrix: dict[str, Any]
    label_distribution: dict[str, Any]
    source_reference_alignment: dict[str, Any]
    created_at: datetime
