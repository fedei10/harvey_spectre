from fastapi import Depends, HTTPException, Request

from app.api.auth import current_user


def get_graph(request: Request):
    return request.app.state.graph


def optional_conversation_store(request: Request):
    """The conversation index, or None when no Postgres pool is configured."""
    return getattr(request.app.state, "conversations", None)


def optional_turn_store(request: Request):
    return getattr(request.app.state, "admin", None)


def optional_signal_store(request: Request):
    return getattr(request.app.state, "signals", None)


def get_conversation_store(request: Request):
    store = optional_conversation_store(request)
    if store is None:
        raise HTTPException(503, "Conversation storage is not configured.")
    return store


def get_feedback_store(request: Request):
    store = getattr(request.app.state, "feedback", None)
    if store is None:
        raise HTTPException(503, "Feedback storage is not configured.")
    return store


def get_profile_store(request: Request):
    store = getattr(request.app.state, "profiles", None)
    if store is None:
        raise HTTPException(503, "Profile storage is not configured.")
    return store


async def chat_rate_limit(request: Request, user: dict = Depends(current_user)) -> None:
    """429 with Retry-After once a user exceeds the per-minute chat budget."""
    limiter = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        return
    allowed, retry_after = await limiter.hit(f"chat:{user['id']}")
    if not allowed:
        raise HTTPException(429, "Too many requests. Please wait a moment.", headers={"Retry-After": str(retry_after)})
