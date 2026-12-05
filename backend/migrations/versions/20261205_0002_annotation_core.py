"""Add versioned guidelines and blind annotation workflow.

Revision ID: 20261205_0002
Revises: 20261205_0001
"""
from alembic import op
import sqlalchemy as sa

revision = "20261205_0002"
down_revision = "20261205_0001"
branch_labels = None
depends_on = None


def _lock_table(table_name: str) -> None:
    op.execute(f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"REVOKE ALL ON TABLE public.{table_name} FROM anon, authenticated")


def upgrade() -> None:
    op.create_table(
        "guideline_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("version_tag", sa.String(80), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'published')", name="ck_guideline_versions_guideline_status_valid"),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "version_tag", name="uq_guideline_versions_dataset_tag"),
    )
    op.create_table(
        "guideline_labels",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("guideline_version_id", sa.Uuid(), nullable=False),
        sa.Column("label_key", sa.String(120), nullable=False),
        sa.Column("display_name", sa.String(160), nullable=False),
        sa.Column("definition", sa.Text(), nullable=False),
        sa.Column("examples", sa.JSON(), nullable=False),
        sa.Column("exclusions", sa.JSON(), nullable=False),
        sa.Column("edge_cases", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(label_key) > 0", name="ck_guideline_labels_label_key_not_empty"),
        sa.ForeignKeyConstraint(["guideline_version_id"], ["guideline_versions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("guideline_version_id", "label_key", name="uq_guideline_labels_version_key"),
        sa.UniqueConstraint("id", "guideline_version_id", name="uq_guideline_labels_id_version"),
    )
    op.create_table(
        "annotation_projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_version_id", sa.Uuid(), nullable=False),
        sa.Column("guideline_version_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'active', 'locked', 'completed')", name="ck_annotation_projects_project_status_valid"),
        sa.ForeignKeyConstraint(["dataset_version_id"], ["dataset_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["guideline_version_id"], ["guideline_versions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "project_members",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("added_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("role IN ('admin', 'annotator', 'adjudicator')", name="ck_project_members_project_member_role_valid"),
        sa.ForeignKeyConstraint(["project_id"], ["annotation_projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("project_id", "user_id"),
    )
    op.create_index("ix_project_members_user", "project_members", ["user_id"])
    op.create_table(
        "project_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("record_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["annotation_projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["record_id"], ["records.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "record_id", name="uq_project_records_project_record"),
    )
    op.create_index("ix_project_records_project", "project_records", ["project_id"])
    op.create_table(
        "annotation_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_record_id", sa.Uuid(), nullable=False),
        sa.Column("annotator_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_by", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(20), server_default="assigned", nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('assigned', 'in_progress', 'submitted', 'cancelled')", name="ck_annotation_tasks_annotation_task_status_valid"),
        sa.ForeignKeyConstraint(["project_record_id"], ["project_records.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_record_id", "annotator_id", name="uq_annotation_tasks_record_annotator"),
        sa.UniqueConstraint("id", "annotator_id", name="uq_annotation_tasks_id_annotator"),
    )
    op.create_index("ix_annotation_tasks_annotator_status", "annotation_tasks", ["annotator_id", "status"])
    op.create_table(
        "annotation_submissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("annotator_id", sa.Uuid(), nullable=False),
        sa.Column("submission_number", sa.Integer(), server_default="1", nullable=False),
        sa.Column("guideline_version_id", sa.Uuid(), nullable=False),
        sa.Column("guideline_label_id", sa.Uuid(), nullable=False),
        sa.Column("confidence_score", sa.Integer(), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("submission_number > 0", name="ck_annotation_submissions_submission_number_positive"),
        sa.CheckConstraint("confidence_score IS NULL OR confidence_score BETWEEN 1 AND 5", name="ck_annotation_submissions_confidence_score_range"),
        sa.ForeignKeyConstraint(["task_id", "annotator_id"], ["annotation_tasks.id", "annotation_tasks.annotator_id"], ondelete="RESTRICT", name="fk_annotation_submissions_task_annotator"),
        sa.ForeignKeyConstraint(["guideline_label_id", "guideline_version_id"], ["guideline_labels.id", "guideline_labels.guideline_version_id"], ondelete="RESTRICT", name="fk_annotation_submissions_label_version"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "submission_number", name="uq_annotation_submissions_task_number"),
    )
    op.create_index("ix_annotation_submissions_annotator", "annotation_submissions", ["annotator_id"])

    for table_name in (
        "guideline_versions",
        "guideline_labels",
        "annotation_projects",
        "project_members",
        "project_records",
        "annotation_tasks",
        "annotation_submissions",
    ):
        _lock_table(table_name)


def downgrade() -> None:
    for table_name in (
        "annotation_submissions",
        "annotation_tasks",
        "project_records",
        "project_members",
        "annotation_projects",
        "guideline_labels",
        "guideline_versions",
    ):
        op.execute(f"DROP TABLE IF EXISTS public.{table_name} CASCADE")
