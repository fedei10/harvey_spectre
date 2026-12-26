import asyncio
import logging
from typing import Annotated, Any
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Path, Request
from fastapi.responses import StreamingResponse

from app.api.auth import User, current_user
from app.api.dependencies import (
    chat_rate_limit,
    get_conversation_store,
    get_feedback_store,
    get_graph,
    optional_conversation_store,
    optional_signal_store,
    optional_turn_store,
)
from app.core.config import settings
from app.schemas.chat import (
    MAX_DOCUMENT_CHARS,
    ChatRequest,
    ChatResponse,
    ConversationResponse,
    ConversationSummary,
    DocumentText,
    FeedbackRequest,
    RenameRequest,
)
from app.services.chat import (
    delete_conversation,
    get_conversation,
    run_chat,
    stream_chat,
)
from app.services.chat_errors import chat_error
from app.services.turns import recorded
from app.services.documents import MAX_FILE_BYTES, UnreadableDocument, extract_text
from app.infrastructure.providers.freellm_api import get_available_models

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(current_user)])
Graph = Annotated[Any, Depends(get_graph)]
ConversationId = Annotated[str, Path(min_length=1, max_length=200)]
Conversations = Annotated[Any, Depends(get_conversation_store)]
Signals = Annotated[Any, Depends(optional_signal_store)]
MaybeConversations = Annotated[Any, Depends(optional_conversation_store)]


async def _record(store, user_id: str, conversation_id: str, message: str) -> None:
    """List the conversation in the user's history; never blocks the chat."""
    if store is None:
        return
    try:
        await store.touch(user_id=user_id, conversation_id=conversation_id, message=message)
    except Exception as exc:
        logger.warning("Could not index conversation (%s)", type(exc).__name__)


@router.get("/models")
async def get_models():
    try:
        return await get_available_models()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "Could not load FreeLLM models.") from exc


@router.post("/chat", response_model=ChatResponse, dependencies=[Depends(chat_rate_limit)])
async def chat_endpoint(
    chat_request: ChatRequest, graph: Graph, user: User, store: MaybeConversations
):
    """Non-streaming compatibility endpoint with conversation memory."""
    conversation_id = chat_request.conversation_id or str(uuid4())
    await _record(store, user["id"], conversation_id, chat_request.message)
    try:
        reply, conversation_id = await run_chat(
            graph, chat_request.message, conversation_id,
            chat_request.model, user_id=user["id"],
            regenerate=chat_request.regenerate,
            mode=chat_request.mode, document=chat_request.document,
        )
    except Exception as exc:
        status, detail = chat_error(exc)
        raise HTTPException(status, detail) from exc
    return ChatResponse(response=reply, conversation_id=conversation_id)


@router.post("/chat/stream", dependencies=[Depends(chat_rate_limit)])
async def chat_stream_endpoint(
    chat_request: ChatRequest, graph: Graph, user: User, store: MaybeConversations, signals: Signals,
    turns: Annotated[Any, Depends(optional_turn_store)],
):
    """Stream backend-owned SSE events, preserving conversation memory."""
    key = settings.FREELLMAPI_API_KEY
    if not key or not key.get_secret_value().strip():
        raise HTTPException(503, "FREELLMAPI_API_KEY is not configured.")
    conversation_id = chat_request.conversation_id or str(uuid4())
    await _record(store, user["id"], conversation_id, chat_request.message)
    return StreamingResponse(
        recorded(stream_chat(graph, chat_request.message, conversation_id,
            chat_request.model, user_id=user["id"],
            regenerate=chat_request.regenerate,
            mode=chat_request.mode, document=chat_request.document, gap_store=signals),
            turns, mode=chat_request.mode, document=bool(chat_request.document)),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/documents", response_model=DocumentText, dependencies=[Depends(chat_rate_limit)])
async def read_document(request: Request):
    """Extract the text of an attached PDF, DOCX or text file. The file is not kept."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(413, "too_large")
    try:
        text, truncated = await asyncio.to_thread(extract_text, bytes(data), MAX_DOCUMENT_CHARS)
    except UnreadableDocument as exc:
        raise HTTPException(422, str(exc)) from exc
    return DocumentText(text=text, truncated=truncated)


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(user: User, store: Conversations):
    return await store.list(user_id=user["id"])


@router.patch("/conversations/{conversation_id}", status_code=204)
async def rename_conversation(
    conversation_id: ConversationId, rename: RenameRequest, user: User, store: Conversations
):
    if not await store.rename(
        user_id=user["id"], conversation_id=conversation_id, title=rename.title
    ):
        raise HTTPException(404, "Conversation not found.")


# Thread IDs are scoped by the Clerk user ID, so a user only ever reaches
# their own conversations; an unknown ID simply has no messages.
@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
async def read_conversation(conversation_id: ConversationId, graph: Graph, user: User):
    messages = await get_conversation(graph, conversation_id, user_id=user["id"])
    return ConversationResponse(conversation_id=conversation_id, messages=messages)


@router.delete("/conversations/{conversation_id}", status_code=204)
async def remove_conversation(
    conversation_id: ConversationId, graph: Graph, user: User, store: MaybeConversations
):
    await delete_conversation(graph, conversation_id, user_id=user["id"])
    if store is not None:
        await store.remove(user_id=user["id"], conversation_id=conversation_id)


@router.post("/feedback", status_code=204)
async def save_feedback(
    feedback: FeedbackRequest,
    user: User,
    store: Annotated[Any, Depends(get_feedback_store)],
):
    await store.save(user_id=user["id"], **feedback.model_dump())
