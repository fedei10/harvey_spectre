import json
import logging
from collections.abc import AsyncIterator
from uuid import uuid4

from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    RemoveMessage,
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


async def drop_last_turn(graph, config: dict, message: str) -> None:
    """Take the latest question and everything after it out of the thread, so
    a regenerated answer replaces that turn instead of repeating it.

    Only when the latest question is the one being resent; otherwise the
    request is an ordinary new turn.
    """
    messages = (await graph.aget_state(config)).values.get("messages", [])
    last = next(
        (i for i in range(len(messages) - 1, -1, -1)
         if isinstance(messages[i], HumanMessage)),
        None,
    )
    if last is None or messages[last].text.strip() != message.strip():
        return
    # Recorded as "summarize": its edge to "llm" needs no messages, unlike
    # the llm node's tool condition, so dropping the only turn also works.
    await graph.aupdate_state(
        config,
        {"messages": [RemoveMessage(id=m.id) for m in messages[last:]]},
        as_node="summarize",
    )


async def run_chat(
    graph,
    message: str,
    conversation_id: str | None,
    model: str | None = None,
    *,
    user_id: str | None = None,
    regenerate: bool = False,
) -> tuple[str, str]:
    conversation_id = conversation_id or str(uuid4())
    if regenerate:
        await drop_last_turn(graph, _config(conversation_id, user_id), message)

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
    regenerate: bool = False,
) -> AsyncIterator[str]:
    conversation_id = conversation_id or str(uuid4())
    yield _event({"type": "start", "message_id": str(uuid4()),
                  "conversation_id": conversation_id})
    has_text = False
    active_tools: dict[str, str] = {}
    try:
        if regenerate:
            await drop_last_turn(graph, _config(conversation_id, user_id), message)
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


def conversation_messages(messages) -> list[dict]:
    """Checkpointed graph messages in the frontend's ChatMessage shape.

    One assistant message per user turn, holding that turn's tool calls and
    text, so a reloaded conversation renders like the live stream did.
    """
    result: list[dict] = []
    reply: dict | None = None
    tools: dict[str, dict] = {}
    for message in messages:
        if isinstance(message, HumanMessage):
            result.append({
                "id": message.id or str(uuid4()),
                "role": "user",
                "text": message.text,
            })
            reply = None
        elif isinstance(message, AIMessage):
            if reply is None:
                reply = {
                    "id": message.id or str(uuid4()),
                    "role": "assistant",
                    "text": "",
                    "state": "complete",
                    "tools": [],
                }
                result.append(reply)
            for call in message.tool_calls:
                activity = {
                    "id": str(call["id"]),
                    "name": str(call["name"]),
                    "input": _tool_output(call.get("args", {})),
                    "state": "running",
                }
                reply["tools"].append(activity)
                tools[activity["id"]] = activity
            reply["text"] += message.text
        elif isinstance(message, ToolMessage):
            activity = tools.get(str(message.tool_call_id))
            if activity is None:
                continue
            failed = message.status == "error"
            activity.update(
                state="error" if failed else "complete",
                output=None if failed else _tool_output(message),
                error=message.text if failed else None,
            )
    # A call without a result was interrupted before the tool finished.
    for activity in tools.values():
        if activity["state"] == "running":
            activity.update(state="error", error="Interrupted.")
    return result


async def get_conversation(graph, conversation_id: str, *, user_id: str) -> list[dict]:
    state = await graph.aget_state(_config(conversation_id, user_id))
    return conversation_messages(state.values.get("messages", []))


async def delete_conversation(graph, conversation_id: str, *, user_id: str) -> None:
    thread = _config(conversation_id, user_id)["configurable"]["thread_id"]
    await graph.checkpointer.adelete_thread(thread)
