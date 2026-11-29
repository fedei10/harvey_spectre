import json
import logging
from collections.abc import AsyncIterator
from uuid import uuid4

from langchain_core.messages import AIMessageChunk, HumanMessage

from app.services.chat_errors import chat_error

logger = logging.getLogger(__name__)


def _config(conversation_id: str, user_id: str | None) -> dict:
    thread = (
        json.dumps([user_id, conversation_id])
        if user_id is not None
        else conversation_id
    )
    return {"configurable": {"thread_id": thread}}


async def run_chat(
    graph,
    message: str,
    conversation_id: str | None,
    model: str | None = None,
    *,
    user_id: str | None = None,
) -> tuple[str, str]:
    conversation_id = conversation_id or str(uuid4())

    result = await graph.ainvoke(
        {"messages": [HumanMessage(content=message)], "model": model},
        _config(conversation_id, user_id),
    )
    response = result["messages"][-1].text
    if not response.strip():
        raise ValueError("The model returned an empty chat response.")
    return response, conversation_id


def _event(payload: dict) -> str:
    # JSON escaping preserves newlines and Unicode across SSE frames.
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def stream_chat(
    graph,
    message: str,
    conversation_id: str | None,
    model: str | None = None,
    *,
    user_id: str | None = None,
) -> AsyncIterator[str]:
    conversation_id = conversation_id or str(uuid4())
    yield _event({"type": "start", "message_id": str(uuid4()),
                  "conversation_id": conversation_id})
    has_text = False
    try:
        async for chunk, meta in graph.astream(
            {"messages": [HumanMessage(content=message)], "model": model},
            _config(conversation_id, user_id),
            stream_mode="messages",
        ):
            if isinstance(chunk, AIMessageChunk) and meta.get("langgraph_node") == "llm":
                text = chunk.text
                if text:
                    has_text = True
                    yield _event({"type": "delta", "text": text})
        if not has_text:
            raise ValueError("The model returned an empty chat response.")
    except Exception as exc:
        logger.warning("Streaming chat failed (%s)", type(exc).__name__)
        _, detail = chat_error(exc)
        yield _event({"type": "error", "message": detail})
    yield _event({"type": "done"})
