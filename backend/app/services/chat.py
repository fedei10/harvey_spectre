import json
import logging
from collections.abc import AsyncIterator
from uuid import uuid4

from langchain_core.messages import AIMessageChunk, HumanMessage, ToolMessage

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


def _tool_output(value):
    if isinstance(value, ToolMessage):
        value = value.content
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    if value is None or isinstance(value, (bool, int, float, list, dict)):
        return value
    return str(value)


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
        async for event in graph.astream_events(
            {"messages": [HumanMessage(content=message)], "model": model},
            _config(conversation_id, user_id),
            version="v2",
        ):
            event_type = event.get("event")
            meta = event.get("metadata", {})
            data = event.get("data", {})
            if (
                event_type == "on_chat_model_stream"
                and meta.get("langgraph_node") == "llm"
            ):
                chunk = data.get("chunk")
                if not isinstance(chunk, AIMessageChunk):
                    continue
                text = chunk.text
                if text:
                    has_text = True
                    yield _event({"type": "delta", "text": text})
            elif event_type == "on_tool_start":
                yield _event({
                    "type": "tool_start",
                    "call_id": str(event["run_id"]),
                    "name": str(event.get("name", "tool")),
                    "input": _tool_output(data.get("input")),
                })
            elif event_type in {"on_tool_end", "on_tool_error"}:
                error = data.get("error")
                yield _event({
                    "type": "tool_result",
                    "call_id": str(event["run_id"]),
                    "name": str(event.get("name", "tool")),
                    "output": _tool_output(data.get("output")),
                    "error": str(error) if error is not None else None,
                })
        if not has_text:
            raise ValueError("The model returned an empty chat response.")
    except Exception as exc:
        logger.warning("Streaming chat failed (%s)", type(exc).__name__)
        _, detail = chat_error(exc)
        yield _event({"type": "error", "message": detail})
    yield _event({"type": "done"})
