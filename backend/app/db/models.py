from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Workspace(Base):
    __tablename__ = "workspaces"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_workspaces_slug"),
        UniqueConstraint("owner_user_id", name="uq_workspaces_owner_user"),
        CheckConstraint("length(name) > 0", name="workspace_name_not_empty"),
        CheckConstraint("length(slug) > 0", name="workspace_slug_not_empty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"
    __table_args__ = (
        CheckConstraint("role IN ('owner', 'admin', 'member')", name="workspace_member_role_valid"),
        Index("ix_workspace_members_user", "user_id"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (
        UniqueConstraint("workspace_id", "slug", name="uq_datasets_workspace_slug"),
        CheckConstraint("length(slug) > 0", name="slug_not_empty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    license_name: Mapped[str] = mapped_column(String(120), nullable=False)
    attribution_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    versions: Mapped[list[DatasetVersion]] = relationship(back_populates="dataset")


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"
    __table_args__ = (
        UniqueConstraint("dataset_id", "version_tag", name="uq_dataset_versions_dataset_tag"),
        CheckConstraint("status IN ('draft', 'imported')", name="status_valid"),
        CheckConstraint("record_count >= 0", name="record_count_nonnegative"),
        CheckConstraint("intent_count >= 0", name="intent_count_nonnegative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    intent_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    dataset: Mapped[Dataset] = relationship(back_populates="versions")
    records: Mapped[list[Record]] = relationship(back_populates="version")


class Record(Base):
    __tablename__ = "records"
    __table_args__ = (
        UniqueConstraint("dataset_version_id", "source_record_id", name="uq_records_version_source_id"),
        UniqueConstraint("dataset_version_id", "source_row_number", name="uq_records_version_source_row"),
        CheckConstraint("source_split IN ('train', 'validation', 'test')", name="source_split_valid"),
        CheckConstraint("source_row_number > 0", name="source_row_positive"),
        CheckConstraint("length(text_content) > 0", name="text_not_empty"),
        Index("ix_records_version_split", "dataset_version_id", "source_split"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_version_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("dataset_versions.id", ondelete="RESTRICT"), nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(100), nullable=False)
    text_content: Mapped[str] = mapped_column(Text, nullable=False)
    source_split: Mapped[str] = mapped_column(String(20), nullable=False)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    version: Mapped[DatasetVersion] = relationship(back_populates="records")
    reference_label: Mapped[RecordReferenceLabel | None] = relationship(back_populates="record", uselist=False)


class RecordReferenceLabel(Base):
    __tablename__ = "record_reference_labels"

    record_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("records.id", ondelete="RESTRICT"), primary_key=True)
    reference_intent: Mapped[str] = mapped_column(String(120), nullable=False)
    reference_source: Mapped[str] = mapped_column(String(120), nullable=False, default="BANKING77", server_default="BANKING77")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    record: Mapped[Record] = relationship(back_populates="reference_label")


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_entity", "entity_type", "entity_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class GuidelineVersion(Base):
    __tablename__ = "guideline_versions"
    __table_args__ = (
        UniqueConstraint("dataset_id", "version_tag", name="uq_guideline_versions_dataset_tag"),
        CheckConstraint("status IN ('draft', 'published')", name="guideline_status_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class GuidelineLabel(Base):
    __tablename__ = "guideline_labels"
    __table_args__ = (
        UniqueConstraint("guideline_version_id", "label_key", name="uq_guideline_labels_version_key"),
        UniqueConstraint("id", "guideline_version_id", name="uq_guideline_labels_id_version"),
        CheckConstraint("length(label_key) > 0", name="label_key_not_empty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    guideline_version_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("guideline_versions.id", ondelete="RESTRICT"), nullable=False)
    label_key: Mapped[str] = mapped_column(String(120), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    definition: Mapped[str] = mapped_column(Text, nullable=False)
    examples: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    exclusions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    edge_cases: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AnnotationProject(Base):
    __tablename__ = "annotation_projects"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'active', 'locked', 'completed')", name="project_status_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_version_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("dataset_versions.id", ondelete="RESTRICT"), nullable=False)
    guideline_version_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("guideline_versions.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProjectMember(Base):
    __tablename__ = "project_members"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'annotator', 'adjudicator')", name="project_member_role_valid"),
        Index("ix_project_members_user", "user_id"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("annotation_projects.id", ondelete="RESTRICT"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    added_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ProjectRecord(Base):
    __tablename__ = "project_records"
    __table_args__ = (
        UniqueConstraint("project_id", "record_id", name="uq_project_records_project_record"),
        Index("ix_project_records_project", "project_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("annotation_projects.id", ondelete="RESTRICT"), nullable=False)
    record_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("records.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AnnotationTask(Base):
    __tablename__ = "annotation_tasks"
    __table_args__ = (
        UniqueConstraint("project_record_id", "annotator_id", name="uq_annotation_tasks_record_annotator"),
        UniqueConstraint("id", "annotator_id", name="uq_annotation_tasks_id_annotator"),
        CheckConstraint("status IN ('assigned', 'in_progress', 'submitted', 'cancelled')", name="annotation_task_status_valid"),
        Index("ix_annotation_tasks_annotator_status", "annotator_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_record_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("project_records.id", ondelete="RESTRICT"), nullable=False)
    annotator_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    assigned_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="assigned", server_default="assigned")
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AnnotationSubmission(Base):
    __tablename__ = "annotation_submissions"
    __table_args__ = (
        UniqueConstraint("task_id", "submission_number", name="uq_annotation_submissions_task_number"),
        ForeignKeyConstraint(
            ["task_id", "annotator_id"],
            ["annotation_tasks.id", "annotation_tasks.annotator_id"],
            ondelete="RESTRICT",
            name="fk_annotation_submissions_task_annotator",
        ),
        ForeignKeyConstraint(
            ["guideline_label_id", "guideline_version_id"],
            ["guideline_labels.id", "guideline_labels.guideline_version_id"],
            ondelete="RESTRICT",
            name="fk_annotation_submissions_label_version",
        ),
        CheckConstraint("submission_number > 0", name="submission_number_positive"),
        CheckConstraint("confidence_score IS NULL OR confidence_score BETWEEN 1 AND 5", name="confidence_score_range"),
        Index("ix_annotation_submissions_annotator", "annotator_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    annotator_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    submission_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    guideline_version_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    guideline_label_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    confidence_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class QualityCheckRun(Base):
    __tablename__ = "quality_check_runs"
    __table_args__ = (
        CheckConstraint("overall_status IN ('pass', 'warning', 'fail')", name="quality_overall_status_valid"),
        Index("ix_quality_check_runs_project_created", "project_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("annotation_projects.id", ondelete="RESTRICT"), nullable=False)
    executed_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    overall_status: Mapped[str] = mapped_column(String(20), nullable=False)
    check_results: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AgreementRun(Base):
    __tablename__ = "agreement_runs"
    __table_args__ = (
        CheckConstraint("compared_records >= 0", name="agreement_compared_nonnegative"),
        CheckConstraint("agreements >= 0", name="agreement_count_nonnegative"),
        Index("ix_agreement_runs_project_created", "project_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("annotation_projects.id", ondelete="RESTRICT"), nullable=False)
    executed_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    annotator_a_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    annotator_b_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    total_project_records: Mapped[int] = mapped_column(Integer, nullable=False)
    compared_records: Mapped[int] = mapped_column(Integer, nullable=False)
    incomplete_pairs: Mapped[int] = mapped_column(Integer, nullable=False)
    agreements: Mapped[int] = mapped_column(Integer, nullable=False)
    observed_agreement: Mapped[float | None] = mapped_column(Float, nullable=True)
    expected_agreement: Mapped[float | None] = mapped_column(Float, nullable=True)
    cohen_kappa: Mapped[float | None] = mapped_column(Float, nullable=True)
    kappa_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    confusion_matrix: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    label_distribution: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    source_reference_alignment: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Adjudication(Base):
    """Append-only human decision for one project record."""

    __tablename__ = "adjudications"
    __table_args__ = (
        UniqueConstraint(
            "project_record_id",
            "decision_number",
            name="uq_adjudications_project_record_decision",
        ),
        UniqueConstraint(
            "id",
            "project_record_id",
            name="uq_adjudications_id_project_record",
        ),
        ForeignKeyConstraint(
            ["guideline_label_id", "guideline_version_id"],
            ["guideline_labels.id", "guideline_labels.guideline_version_id"],
            ondelete="RESTRICT",
            name="fk_adjudications_label_version",
        ),
        ForeignKeyConstraint(
            ["supersedes_adjudication_id", "project_record_id"],
            ["adjudications.id", "adjudications.project_record_id"],
            ondelete="RESTRICT",
            name="fk_adjudications_supersedes_same_record",
        ),
        CheckConstraint("decision_number > 0", name="adjudication_decision_number_positive"),
        CheckConstraint("length(rationale) >= 10", name="adjudication_rationale_min_length"),
        CheckConstraint(
            "supersedes_adjudication_id IS NULL OR supersedes_adjudication_id <> id",
            name="adjudication_cannot_supersede_itself",
        ),
        Index(
            "ix_adjudications_project_record_decision",
            "project_record_id",
            "decision_number",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_record_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("project_records.id", ondelete="RESTRICT"),
        nullable=False,
    )
    adjudicator_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    guideline_version_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    guideline_label_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    decision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    revision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    supersedes_adjudication_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DatasetExport(Base):
    """Immutable metadata for a generated adjudicated CSV export."""

    __tablename__ = "dataset_exports"
    __table_args__ = (
        CheckConstraint("format = 'csv'", name="dataset_export_format_csv_only"),
        CheckConstraint("record_count >= 0", name="dataset_export_record_count_nonnegative"),
        CheckConstraint("length(sha256) = 64", name="dataset_export_sha256_length"),
        Index("ix_dataset_exports_project_created", "project_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("annotation_projects.id", ondelete="RESTRICT"), nullable=False
    )
    dataset_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("dataset_versions.id", ondelete="RESTRICT"), nullable=False
    )
    guideline_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("guideline_versions.id", ondelete="RESTRICT"), nullable=False
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    format: Mapped[str] = mapped_column(String(10), nullable=False, default="csv", server_default="csv")
    file_name: Mapped[str] = mapped_column(String(200), nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    manifest: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
