import json
import logging
from collections.abc import AsyncIterator
from uuid import uuid4

from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    ToolMessage,
)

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
    active_tools: dict[str, str] = {}
    try:
        async for mode, data in graph.astream(
            {"messages": [HumanMessage(content=message)], "model": model},
            _config(conversation_id, user_id),
            stream_mode=["messages", "updates"],
        ):
            if mode == "messages":
                chunk, meta = data
                if not (
                    isinstance(chunk, AIMessageChunk)
                    and meta.get("langgraph_node") == "llm"
                ):
                    continue
                text = chunk.text
                if text:
                    has_text = True
                    yield _event({"type": "delta", "text": text})
                continue

            if mode != "updates" or not isinstance(data, dict):
                continue

            for message in data.get("llm", {}).get("messages", []):
                if not isinstance(message, AIMessage):
                    continue
                for call in message.tool_calls:
                    call_id = str(call["id"])
                    name = str(call["name"])
                    active_tools[call_id] = name
                    yield _event({
                        "type": "tool_start",
                        "call_id": call_id,
                        "name": name,
                        "input": _tool_output(call.get("args", {})),
                    })

            for message in data.get("tools", {}).get("messages", []):
                if not isinstance(message, ToolMessage):
                    continue
                call_id = str(message.tool_call_id)
                name = message.name or active_tools.get(call_id, "tool")
                failed = message.status == "error"
                yield _event({
                    "type": "tool_result",
                    "call_id": call_id,
                    "name": name,
                    "output": None if failed else _tool_output(message),
                    "error": message.text if failed else None,
                })
                active_tools.pop(call_id, None)
        if not has_text:
            raise ValueError("The model returned an empty chat response.")
    except Exception as exc:
        logger.warning("Streaming chat failed (%s)", type(exc).__name__)
        _, detail = chat_error(exc)
        for call_id, name in active_tools.items():
            yield _event({
                "type": "tool_result",
                "call_id": call_id,
                "name": name,
                "output": None,
                "error": detail,
            })
        yield _event({"type": "error", "message": detail})
    yield _event({"type": "done"})
