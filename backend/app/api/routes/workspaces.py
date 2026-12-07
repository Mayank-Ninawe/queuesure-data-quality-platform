import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import UserIdentity, get_current_user
from app.db.models import Workspace, WorkspaceMember
from app.db.session import get_db
from app.services.workspace_access import ensure_personal_workspace

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


def _workspace_payload(workspace: Workspace, role: str) -> dict:
    return {
        "id": str(workspace.id),
        "name": workspace.name,
        "slug": workspace.slug,
        "owner_user_id": str(workspace.owner_user_id),
        "role": role,
        "created_at": workspace.created_at.isoformat() if workspace.created_at else None,
    }


@router.get("")
def list_my_workspaces(
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    rows = db.execute(
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == uuid.UUID(current_user.user_id))
        .order_by(Workspace.created_at)
    ).all()
    return [_workspace_payload(workspace, role) for workspace, role in rows]


@router.post("/bootstrap")
def bootstrap_personal_workspace(
    db: Session = Depends(get_db),
    current_user: UserIdentity = Depends(get_current_user),
):
    """Idempotently provision the signed-in user's personal workspace."""
    workspace = ensure_personal_workspace(db, current_user)
    return _workspace_payload(workspace, "owner")
