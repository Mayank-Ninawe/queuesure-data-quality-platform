from fastapi import APIRouter, Depends

from app.core.security import (
    UserIdentity,
    get_current_user,
)


router = APIRouter(tags=["Authentication"])


@router.get(
    "/auth/me",
    response_model=UserIdentity,
)
def read_current_user(
    current_user: UserIdentity = Depends(
        get_current_user
    ),
):
    return current_user