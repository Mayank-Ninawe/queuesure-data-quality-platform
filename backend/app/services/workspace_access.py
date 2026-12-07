from __future__ import annotations

import re
import uuid

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import UserIdentity
from app.db.models import (
    AnnotationProject,
    Dataset,
    DatasetVersion,
    ProjectMember,
    Workspace,
    WorkspaceMember,
)


def ensure_personal_workspace(db: Session, user: UserIdentity) -> Workspace:
    """Return the user's personal workspace, creating it once when necessary."""
    user_id = uuid.UUID(user.user_id)
    workspace = db.scalar(select(Workspace).where(Workspace.owner_user_id == user_id))
    if workspace is None:
        email_prefix = (user.email or "my").split("@", 1)[0].lower()
        safe_prefix = re.sub(r"[^a-z0-9]+", "-", email_prefix).strip("-") or "my"
        slug = f"{safe_prefix[:40]}-{user_id.hex[:8]}"
        workspace = Workspace(
            name=f"{safe_prefix.replace('-', ' ').title()[:105]} Workspace",
            slug=slug,
            owner_user_id=user_id,
        )
        db.add(workspace)
        try:
            db.flush()
            db.add(WorkspaceMember(
                workspace_id=workspace.id,
                user_id=user_id,
                role="owner",
                invited_by=user_id,
            ))
            db.commit()
            db.refresh(workspace)
        except IntegrityError:
            db.rollback()
            workspace = db.scalar(select(Workspace).where(Workspace.owner_user_id == user_id))
            if workspace is None:
                raise
    else:
        membership = db.get(WorkspaceMember, {"workspace_id": workspace.id, "user_id": user_id})
        if membership is None:
            db.add(WorkspaceMember(
                workspace_id=workspace.id,
                user_id=user_id,
                role="owner",
                invited_by=user_id,
            ))
            db.commit()
        elif membership.role != "owner":
            membership.role = "owner"
            db.commit()
    return workspace


def require_dataset_access(
    db: Session,
    dataset_id: uuid.UUID,
    user_id: str,
    allowed_roles: set[str] | None = None,
) -> Dataset:
    row = db.execute(
        select(Dataset, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Dataset.workspace_id)
        .where(Dataset.id == dataset_id, WorkspaceMember.user_id == uuid.UUID(user_id))
    ).first()
    if row is None:
        # Hide whether a dataset exists in a different workspace.
        raise HTTPException(status_code=404, detail="Dataset not found.")
    dataset, role = row
    if allowed_roles is not None and role not in allowed_roles:
        raise HTTPException(status_code=403, detail="Workspace owner or administrator access is required.")
    return dataset


def require_project_access(
    db: Session,
    project_id: uuid.UUID,
    user_id: str,
    allowed_workspace_roles: set[str] | None = None,
    allowed_project_roles: set[str] | None = None,
) -> tuple[AnnotationProject, str, str | None]:
    """Verify workspace membership and, optionally, project membership."""

    user_uuid = uuid.UUID(user_id)

    row = db.execute(
        select(
            AnnotationProject,
            WorkspaceMember.role,
            ProjectMember.role,
        )
        .join(
            DatasetVersion,
            DatasetVersion.id == AnnotationProject.dataset_version_id,
        )
        .join(
            Dataset,
            Dataset.id == DatasetVersion.dataset_id,
        )
        .join(
            WorkspaceMember,
            WorkspaceMember.workspace_id == Dataset.workspace_id,
        )
        .outerjoin(
            ProjectMember,
            and_(
                ProjectMember.project_id == AnnotationProject.id,
                ProjectMember.user_id == user_uuid,
            ),
        )
        .where(
            AnnotationProject.id == project_id,
            WorkspaceMember.user_id == user_uuid,
        )
    ).first()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Annotation project not found.",
        )

    project, workspace_role, project_role = row

    if (
        allowed_workspace_roles is not None
        and workspace_role not in allowed_workspace_roles
    ):
        raise HTTPException(
            status_code=403,
            detail="Workspace owner or administrator access is required.",
        )

    if (
        allowed_project_roles is not None
        and project_role not in allowed_project_roles
    ):
        raise HTTPException(
            status_code=403,
            detail="Required project membership is missing.",
        )

    return project, workspace_role, project_role
