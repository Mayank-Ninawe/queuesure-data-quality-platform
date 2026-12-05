from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class DatasetCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=2, max_length=160)
    description: str | None = None
    source_name: str = Field(min_length=2, max_length=160)
    source_url: HttpUrl | None = None
    license_name: str = Field(min_length=2, max_length=120)
    attribution_text: str = Field(min_length=5)


class DatasetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    slug: str
    name: str
    description: str | None
    source_name: str
    source_url: str | None
    license_name: str
    attribution_text: str
    created_by: UUID
    created_at: datetime


class DatasetVersionCreate(BaseModel):
    version_tag: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    notes: str | None = None


class DatasetVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dataset_id: UUID
    version_tag: str
    status: str
    notes: str | None
    record_count: int
    intent_count: int
    created_by: UUID
    created_at: datetime
    imported_at: datetime | None


class RecordRead(BaseModel):
    id: UUID
    source_record_id: str
    text: str
    source_split: str
    source_row_number: int


class RecordPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[RecordRead]


class ImportResult(BaseModel):
    dataset_version_id: UUID
    status: str
    imported_count: int
    intent_count: int
