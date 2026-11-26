from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.db.repository import get_default_user, update_user
from backend.schemas import UserResponse, UserUpdateRequest

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
def read_current_user() -> UserResponse:
    """Return the active local user profile from PostgreSQL."""
    try:
        user = get_default_user()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")
    return UserResponse(**user)


@router.patch("/me", response_model=UserResponse)
def patch_current_user(payload: UserUpdateRequest) -> UserResponse:
    """Update the active user's display name, email, or theme preference."""
    try:
        user = get_default_user()
        updated = update_user(
            user_id=user["id"],
            name=payload.name.strip() if payload.name is not None else None,
            email=payload.email.strip() if payload.email is not None else None,
            theme=payload.theme,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")

    if not updated:
        raise HTTPException(status_code=404, detail="User not found.")
    return UserResponse(**updated)
