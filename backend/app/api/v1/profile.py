from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.api.auth import User
from app.api.dependencies import get_profile_store
from app.schemas.profile import ProfileRequest

router = APIRouter()


@router.put("/profile", status_code=204)
async def save_profile(
    answers: ProfileRequest, user: User, store: Annotated[Any, Depends(get_profile_store)]
):
    """Save the signed-in user's onboarding answers; safe to repeat."""
    await store.save(user_id=user["id"], **answers.model_dump())
