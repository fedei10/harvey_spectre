from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, Request

from app.core.config import settings


async def current_user(request: Request) -> dict:
    authorization = request.headers.get("authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Login required.")
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            for last in (False, True):  # one slow Clerk call must not fail the chat
                try:
                    response = await client.get(
                        settings.AUTH_ORIGIN.rstrip("/") + "/api/auth/session",
                        headers={"Authorization": authorization},
                    )
                    break
                except httpx.TransportError:
                    if last:
                        raise
        if response.status_code == 401:
            raise HTTPException(401, "Login required.")
        response.raise_for_status()
        session = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(503, "Authentication unavailable.") from exc
    user = session.get("user") if isinstance(session, dict) else None
    if not isinstance(user, dict) or not isinstance(user.get("id"), str):
        raise HTTPException(401, "Login required.")
    if user.get("role") not in ("user", "admin"):
        raise HTTPException(403, "Access denied.")
    return user


User = Annotated[dict, Depends(current_user)]


async def require_admin(user: User):
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator access required.")
