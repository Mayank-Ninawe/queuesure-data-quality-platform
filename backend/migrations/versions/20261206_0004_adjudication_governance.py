"""Add append-only adjudication decisions and governed export history.

Revision ID: 20261206_0004
Revises: 20261206_0003
"""
from alembic import op
import sqlalchemy as sa

revision = "20261206_0004"
down_revision = "20261206_0003"
branch_labels = None
depends_on = None


def _lock_table(table_name: str) -> None:
    op.execute(f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"REVOKE ALL ON TABLE public.{table_name} FROM anon, authenticated")


def upgrade() -> None:
    op.create_table(
        "adjudications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_record_id", sa.Uuid(), nullable=False),
        sa.Column("adjudicator_id", sa.Uuid(), nullable=False),
        sa.Column("guideline_version_id", sa.Uuid(), nullable=False),
        sa.Column("guideline_label_id", sa.Uuid(), nullable=False),
        sa.Column("decision_number", sa.Integer(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("revision_reason", sa.Text(), nullable=True),
        sa.Column("supersedes_adjudication_id", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("decision_number > 0", name="ck_adjudications_adjudication_decision_number_positive"),
        sa.CheckConstraint("length(rationale) >= 10", name="ck_adjudications_adjudication_rationale_min_length"),
        sa.CheckConstraint(
            "supersedes_adjudication_id IS NULL OR supersedes_adjudication_id <> id",
            name="ck_adjudications_adjudication_cannot_supersede_itself",
        ),
        sa.ForeignKeyConstraint(["project_record_id"], ["project_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["guideline_label_id", "guideline_version_id"],
            ["guideline_labels.id", "guideline_labels.guideline_version_id"],
            ondelete="RESTRICT",
            name="fk_adjudications_label_version",
        ),
        sa.ForeignKeyConstraint(
            ["supersedes_adjudication_id", "project_record_id"],
            ["adjudications.id", "adjudications.project_record_id"],
            ondelete="RESTRICT",
            name="fk_adjudications_supersedes_same_record",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_record_id", "decision_number", name="uq_adjudications_project_record_decision"),
        sa.UniqueConstraint("id", "project_record_id", name="uq_adjudications_id_project_record"),
    )
    op.create_index(
        "ix_adjudications_project_record_decision",
        "adjudications",
        ["project_record_id", "decision_number"],
    )

    op.create_table(
        "dataset_exports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("dataset_version_id", sa.Uuid(), nullable=False),
        sa.Column("guideline_version_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("format", sa.String(length=10), server_default="csv", nullable=False),
        sa.Column("file_name", sa.String(length=200), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("format = 'csv'", name="ck_dataset_exports_dataset_export_format_csv_only"),
        sa.CheckConstraint("record_count >= 0", name="ck_dataset_exports_dataset_export_record_count_nonnegative"),
        sa.CheckConstraint("length(sha256) = 64", name="ck_dataset_exports_dataset_export_sha256_length"),
        sa.ForeignKeyConstraint(["project_id"], ["annotation_projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["dataset_version_id"], ["dataset_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["guideline_version_id"], ["guideline_versions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_dataset_exports_project_created",
        "dataset_exports",
        ["project_id", "created_at"],
    )

    _lock_table("adjudications")
    _lock_table("dataset_exports")

    # Both decisions and export manifests are append-only in the database.
    op.execute("""
        CREATE OR REPLACE FUNCTION public.queuesure_reject_immutable_change()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'QueueSure audit artifacts are append-only; create a new revision instead.';
        END;
        $$;
    """)
    op.execute("""
        CREATE TRIGGER trg_adjudications_immutable
        BEFORE UPDATE OR DELETE ON public.adjudications
        FOR EACH ROW EXECUTE FUNCTION public.queuesure_reject_immutable_change();
    """)
    op.execute("""
        CREATE TRIGGER trg_dataset_exports_immutable
        BEFORE UPDATE OR DELETE ON public.dataset_exports
        FOR EACH ROW EXECUTE FUNCTION public.queuesure_reject_immutable_change();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_dataset_exports_immutable ON public.dataset_exports")
    op.execute("DROP TRIGGER IF EXISTS trg_adjudications_immutable ON public.adjudications")
    op.execute("DROP FUNCTION IF EXISTS public.queuesure_reject_immutable_change()")
    op.drop_index("ix_dataset_exports_project_created", table_name="dataset_exports")
    op.drop_table("dataset_exports")
    op.drop_index("ix_adjudications_project_record_decision", table_name="adjudications")
    op.drop_table("adjudications")
