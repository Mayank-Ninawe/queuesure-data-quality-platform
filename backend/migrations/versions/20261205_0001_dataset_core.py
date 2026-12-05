"""Create QueueSure dataset management tables.

Revision ID: 20261205_0001
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "20261205_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "datasets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source_name", sa.String(length=160), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("license_name", sa.String(length=120), nullable=False),
        sa.Column("attribution_text", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(slug) > 0", name="ck_datasets_slug_not_empty"),
        sa.PrimaryKeyConstraint("id", name="pk_datasets"),
        sa.UniqueConstraint("slug", name="uq_datasets_slug"),
    )

    op.create_table(
        "dataset_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("version_tag", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("record_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("intent_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'imported')", name="ck_dataset_versions_status_valid"),
        sa.CheckConstraint("record_count >= 0", name="ck_dataset_versions_record_count_nonnegative"),
        sa.CheckConstraint("intent_count >= 0", name="ck_dataset_versions_intent_count_nonnegative"),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="RESTRICT", name="fk_dataset_versions_dataset_id_datasets"),
        sa.PrimaryKeyConstraint("id", name="pk_dataset_versions"),
        sa.UniqueConstraint("dataset_id", "version_tag", name="uq_dataset_versions_dataset_tag"),
    )

    op.create_table(
        "records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_version_id", sa.Uuid(), nullable=False),
        sa.Column("source_record_id", sa.String(length=100), nullable=False),
        sa.Column("text_content", sa.Text(), nullable=False),
        sa.Column("source_split", sa.String(length=20), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("source_split IN ('train', 'validation', 'test')", name="ck_records_source_split_valid"),
        sa.CheckConstraint("source_row_number > 0", name="ck_records_source_row_positive"),
        sa.CheckConstraint("length(text_content) > 0", name="ck_records_text_not_empty"),
        sa.ForeignKeyConstraint(["dataset_version_id"], ["dataset_versions.id"], ondelete="RESTRICT", name="fk_records_dataset_version_id_dataset_versions"),
        sa.PrimaryKeyConstraint("id", name="pk_records"),
        sa.UniqueConstraint("dataset_version_id", "source_record_id", name="uq_records_version_source_id"),
        sa.UniqueConstraint("dataset_version_id", "source_row_number", name="uq_records_version_source_row"),
    )
    op.create_index("ix_records_version_split", "records", ["dataset_version_id", "source_split"])

    op.create_table(
        "record_reference_labels",
        sa.Column("record_id", sa.Uuid(), nullable=False),
        sa.Column("reference_intent", sa.String(length=120), nullable=False),
        sa.Column("reference_source", sa.String(length=120), server_default="BANKING77", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["record_id"], ["records.id"], ondelete="RESTRICT", name="fk_record_reference_labels_record_id_records"),
        sa.PrimaryKeyConstraint("record_id", name="pk_record_reference_labels"),
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_audit_events"),
    )
    op.create_index("ix_audit_events_entity", "audit_events", ["entity_type", "entity_id"])

    # These tables are accessed through the FastAPI backend only.
    # Do not expose them directly through Supabase's browser-facing API roles.
    for table_name in (
        "datasets",
        "dataset_versions",
        "records",
        "record_reference_labels",
        "audit_events",
    ):
        op.execute(f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON TABLE public.{table_name} FROM anon, authenticated")


def downgrade() -> None:
    op.drop_index("ix_audit_events_entity", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_table("record_reference_labels")
    op.drop_index("ix_records_version_split", table_name="records")
    op.drop_table("records")
    op.drop_table("dataset_versions")
    op.drop_table("datasets")
