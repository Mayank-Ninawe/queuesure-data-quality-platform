"""Add workspace tenancy and backfill existing QueueSure data.

Revision ID: 20261207_0005
Revises: 20261206_0004
"""
from alembic import op
import sqlalchemy as sa

revision = "20261207_0005"
down_revision = "20261206_0004"
branch_labels = None
depends_on = None


def _lock_table(table_name: str) -> None:
    op.execute(f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"REVOKE ALL ON TABLE public.{table_name} FROM anon, authenticated")


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(name) > 0", name="ck_workspaces_workspace_name_not_empty"),
        sa.CheckConstraint("length(slug) > 0", name="ck_workspaces_workspace_slug_not_empty"),
        sa.PrimaryKeyConstraint("id", name="pk_workspaces"),
        sa.UniqueConstraint("slug", name="uq_workspaces_slug"),
        sa.UniqueConstraint("owner_user_id", name="uq_workspaces_owner_user"),
    )
    op.create_table(
        "workspace_members",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("invited_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("role IN ('owner', 'admin', 'member')", name="ck_workspace_members_workspace_member_role_valid"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE", name="fk_workspace_members_workspace_id_workspaces"),
        sa.PrimaryKeyConstraint("workspace_id", "user_id", name="pk_workspace_members"),
    )
    op.create_index("ix_workspace_members_user", "workspace_members", ["user_id"])

    op.add_column("datasets", sa.Column("workspace_id", sa.Uuid(), nullable=True))

    # Create one initial workspace for each existing dataset creator.
    op.execute("""
        INSERT INTO public.workspaces (id, name, slug, owner_user_id, created_at)
        SELECT gen_random_uuid(), 'My Workspace',
               'workspace-' || substr(replace(owner_id::text, '-', ''), 1, 12),
               owner_id, now()
        FROM (SELECT DISTINCT created_by AS owner_id FROM public.datasets) AS owners
    """)
    op.execute("""
        INSERT INTO public.workspace_members (workspace_id, user_id, role, invited_by, created_at)
        SELECT id, owner_user_id, 'owner', owner_user_id, now()
        FROM public.workspaces
    """)
    op.execute("""
        UPDATE public.datasets AS d
        SET workspace_id = w.id
        FROM public.workspaces AS w
        WHERE w.owner_user_id = d.created_by
    """)

    # Preserve current annotators and adjudicators as members of the workspace
    # containing the projects to which they already belong.
    op.execute("""
        INSERT INTO public.workspace_members (workspace_id, user_id, role, invited_by, created_at)
        SELECT DISTINCT d.workspace_id, pm.user_id, 'member', w.owner_user_id, now()
        FROM public.project_members AS pm
        JOIN public.annotation_projects AS ap ON ap.id = pm.project_id
        JOIN public.dataset_versions AS dv ON dv.id = ap.dataset_version_id
        JOIN public.datasets AS d ON d.id = dv.dataset_id
        JOIN public.workspaces AS w ON w.id = d.workspace_id
        WHERE pm.user_id <> w.owner_user_id
        ON CONFLICT (workspace_id, user_id) DO NOTHING
    """)

    op.alter_column("datasets", "workspace_id", nullable=False)
    op.drop_constraint("uq_datasets_slug", "datasets", type_="unique")
    op.create_unique_constraint("uq_datasets_workspace_slug", "datasets", ["workspace_id", "slug"])
    op.create_index("ix_datasets_workspace_id", "datasets", ["workspace_id"])
    op.create_foreign_key(
        "fk_datasets_workspace_id_workspaces",
        "datasets", "workspaces", ["workspace_id"], ["id"], ondelete="RESTRICT",
    )

    _lock_table("workspaces")
    _lock_table("workspace_members")


def downgrade() -> None:
    # Downgrade is intended only before customers create same-slug datasets
    # in different workspaces, because the original schema had global slugs.
    op.drop_constraint("fk_datasets_workspace_id_workspaces", "datasets", type_="foreignkey")
    op.drop_index("ix_datasets_workspace_id", table_name="datasets")
    op.drop_constraint("uq_datasets_workspace_slug", "datasets", type_="unique")
    op.create_unique_constraint("uq_datasets_slug", "datasets", ["slug"])
    op.drop_column("datasets", "workspace_id")
    op.drop_index("ix_workspace_members_user", table_name="workspace_members")
    op.drop_table("workspace_members")
    op.drop_table("workspaces")
