"""Add persisted dataset quality and agreement calculation runs.

Revision ID: 20261206_0003
Revises: 20261205_0002
"""
from alembic import op
import sqlalchemy as sa

revision = "20261206_0003"
down_revision = "20261205_0002"
branch_labels = None
depends_on = None


def _lock_table(table_name: str) -> None:
    op.execute(f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"REVOKE ALL ON TABLE public.{table_name} FROM anon, authenticated")


def upgrade() -> None:
    op.create_table(
        "quality_check_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("executed_by", sa.Uuid(), nullable=False),
        sa.Column("overall_status", sa.String(length=20), nullable=False),
        sa.Column("check_results", sa.JSON(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("overall_status IN ('pass', 'warning', 'fail')", name="ck_quality_check_runs_quality_overall_status_valid"),
        sa.ForeignKeyConstraint(["project_id"], ["annotation_projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_quality_check_runs_project_created",
        "quality_check_runs",
        ["project_id", "created_at"],
    )

    op.create_table(
        "agreement_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("executed_by", sa.Uuid(), nullable=False),
        sa.Column("annotator_a_id", sa.Uuid(), nullable=False),
        sa.Column("annotator_b_id", sa.Uuid(), nullable=False),
        sa.Column("total_project_records", sa.Integer(), nullable=False),
        sa.Column("compared_records", sa.Integer(), nullable=False),
        sa.Column("incomplete_pairs", sa.Integer(), nullable=False),
        sa.Column("agreements", sa.Integer(), nullable=False),
        sa.Column("observed_agreement", sa.Float(), nullable=True),
        sa.Column("expected_agreement", sa.Float(), nullable=True),
        sa.Column("cohen_kappa", sa.Float(), nullable=True),
        sa.Column("kappa_note", sa.Text(), nullable=True),
        sa.Column("confusion_matrix", sa.JSON(), nullable=False),
        sa.Column("label_distribution", sa.JSON(), nullable=False),
        sa.Column("source_reference_alignment", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("compared_records >= 0", name="ck_agreement_runs_agreement_compared_nonnegative"),
        sa.CheckConstraint("agreements >= 0", name="ck_agreement_runs_agreement_count_nonnegative"),
        sa.ForeignKeyConstraint(["project_id"], ["annotation_projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agreement_runs_project_created",
        "agreement_runs",
        ["project_id", "created_at"],
    )

    _lock_table("quality_check_runs")
    _lock_table("agreement_runs")


def downgrade() -> None:
    op.drop_index("ix_agreement_runs_project_created", table_name="agreement_runs")
    op.drop_table("agreement_runs")
    op.drop_index("ix_quality_check_runs_project_created", table_name="quality_check_runs")
    op.drop_table("quality_check_runs")
