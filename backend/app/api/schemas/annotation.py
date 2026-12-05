from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class GuidelineLabelCreate(BaseModel):
    label_key: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_?.-]+$")
    display_name: str = Field(min_length=2, max_length=160)
    definition: str = Field(min_length=15, max_length=4000)
    examples: list[str] = Field(default_factory=list, max_length=10)
    exclusions: list[str] = Field(default_factory=list, max_length=10)
    edge_cases: list[str] = Field(default_factory=list, max_length=10)


class GuidelineCreate(BaseModel):
    dataset_id: UUID
    version_tag: str = Field(min_length=2, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    title: str = Field(min_length=3, max_length=160)
    instructions: str = Field(min_length=30, max_length=12000)
    labels: list[GuidelineLabelCreate] = Field(min_length=2, max_length=200)

    @field_validator("labels")
    @classmethod
    def unique_label_keys(cls, labels):
        keys = [label.label_key for label in labels]
        if len(keys) != len(set(keys)):
            raise ValueError("Guideline label keys must be unique.")
        return labels


class GuidelineLabelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    label_key: str
    display_name: str
    definition: str
    examples: list[str]
    exclusions: list[str]
    edge_cases: list[str]


class GuidelineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    dataset_id: UUID
    version_tag: str
    title: str
    instructions: str
    status: str
    created_at: datetime
    published_at: datetime | None
    labels: list[GuidelineLabelRead]


class ProjectCreate(BaseModel):
    dataset_version_id: UUID
    guideline_version_id: UUID
    name: str = Field(min_length=3, max_length=160)


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    dataset_version_id: UUID
    guideline_version_id: UUID
    name: str
    status: str
    created_by: UUID
    created_at: datetime
    activated_at: datetime | None


class ProjectMemberCreate(BaseModel):
    user_id: UUID
    role: str = Field(pattern=r"^(annotator|adjudicator)$")


class AssignmentCreate(BaseModel):
    annotator_ids: list[UUID] = Field(min_length=2, max_length=2)
    record_ids: list[UUID] | None = None

    @model_validator(mode="after")
    def validate_unique_ids(self):
        if len(set(self.annotator_ids)) != 2:
            raise ValueError("Exactly two distinct annotator IDs are required.")
        if self.record_ids is not None and len(set(self.record_ids)) != len(self.record_ids):
            raise ValueError("record_ids must not contain duplicates.")
        if self.record_ids is not None and not self.record_ids:
            raise ValueError("record_ids cannot be an empty list.")
        return self


class AssignmentResult(BaseModel):
    project_id: UUID
    status: str
    records_assigned: int
    annotator_count: int
    tasks_created: int


class TaskSummary(BaseModel):
    task_id: UUID
    project_id: UUID
    project_name: str
    source_record_id: str
    source_split: str
    status: str
    assigned_at: datetime


class GuidelineForTask(BaseModel):
    version_tag: str
    title: str
    instructions: str
    labels: list[GuidelineLabelRead]


class TaskDetail(BaseModel):
    task_id: UUID
    project_id: UUID
    project_name: str
    record_id: UUID
    source_record_id: str
    text: str
    source_split: str
    status: str
    guideline: GuidelineForTask


class AnnotationSubmit(BaseModel):
    label_key: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_?.-]+$")
    confidence_score: int | None = Field(default=None, ge=1, le=5)
    rationale: str | None = Field(default=None, max_length=2000)


class SubmissionRead(BaseModel):
    id: UUID
    task_id: UUID
    submission_number: int
    status: str
    submitted_at: datetime


class ProjectProgress(BaseModel):
    project_id: UUID
    project_status: str
    records_in_project: int
    total_tasks: int
    assigned: int
    in_progress: int
    submitted: int
    cancelled: int
