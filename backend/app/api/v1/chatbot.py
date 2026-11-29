from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.api.auth import User, current_user
from app.api.dependencies import get_graph
from app.core.config import settings
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat import run_chat, stream_chat
from app.services.chat_errors import chat_error
from app.infrastructure.providers.freellm_api import get_available_models

router = APIRouter(dependencies=[Depends(current_user)])
Graph = Annotated[Any, Depends(get_graph)]


@router.get("/models")
async def get_models():
    try:
        return await get_available_models()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "Could not load FreeLLM models.") from exc


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(chat_request: ChatRequest, graph: Graph, user: User):
    """Non-streaming compatibility endpoint with conversation memory."""
    try:
        reply, conversation_id = await run_chat(
            graph, chat_request.message, chat_request.conversation_id,
            chat_request.model, user_id=user["id"]
        )
    except Exception as exc:
        status, detail = chat_error(exc)
        raise HTTPException(status, detail) from exc
    return ChatResponse(response=reply, conversation_id=conversation_id)


@router.post("/chat/stream")
async def chat_stream_endpoint(chat_request: ChatRequest, graph: Graph, user: User):
    """Stream backend-owned SSE events, preserving conversation memory."""
    key = settings.FREELLMAPI_API_KEY
    if not key or not key.get_secret_value().strip():
        raise HTTPException(503, "FREELLMAPI_API_KEY is not configured.")
    return StreamingResponse(
        stream_chat(graph, chat_request.message, chat_request.conversation_id,
            chat_request.model, user_id=user["id"]),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )
