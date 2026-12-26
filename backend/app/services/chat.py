import asyncio
import json
import logging
import time

from app.infrastructure.telemetry import TOOLS, event, graph_run
from collections.abc import AsyncIterator
from uuid import uuid4

from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    RemoveMessage,
    ToolMessage,
)

from app.ai_engineering.agent.nodes.verify import CITATION, plain_hyphens
from app.ai_engineering.legal_rag.improvement import turn_signals
from app.services.chat_errors import chat_error

logger = logging.getLogger(__name__)


def unseen_citations(messages) -> list[str]:
    """Citations in the last answer that nothing earlier in the conversation showed."""
    if not messages or not isinstance(messages[-1], AIMessage):
        return []
    shown = " ".join(f"{m.text} {getattr(m, 'artifact', None) or ''}" for m in messages[:-1])
    answer = plain_hyphens(messages[-1].text)
    return sorted(set(CITATION.findall(answer)) - set(CITATION.findall(shown)))


def _config(conversation_id: str, user_id: str | None) -> dict:
    thread = (
        json.dumps([user_id, conversation_id])
        if user_id is not None
        else conversation_id
    )
    return {"configurable": {"thread_id": thread}}


def _turn(message: str, model: str | None, mode: str | None, document: str | None) -> dict:
    turn = {"messages": [HumanMessage(content=message)], "model": model, "mode": mode}
    # Left out otherwise, so an earlier attachment stays with the conversation.
    return {**turn, "document": document} if document else turn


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
    mode: str | None = None,
    document: str | None = None,
) -> tuple[str, str]:
    conversation_id = conversation_id or str(uuid4())
    if regenerate:
        await drop_last_turn(graph, _config(conversation_id, user_id), message)

    result = await graph.ainvoke(
        _turn(message, model, mode, document),
        {**_config(conversation_id, user_id), **graph_run()},
    )
    response = result["messages"][-1].text
    if not response.strip():
        raise ValueError("The model returned an empty chat response.")
    return response, conversation_id


async def record_gaps(graph, store, message: str, conversation_id: str, user_id: str | None) -> None:
    """Note what the index could not answer. Never affects the reply."""
    if store is None:
        return
    try:
        async with asyncio.timeout(3):
            messages = (await graph.aget_state(_config(conversation_id, user_id))).values.get("messages", [])
            start = next(i for i in range(len(messages) - 1, -1, -1) if isinstance(messages[i], HumanMessage))
            if signals := turn_signals(message, messages[start:]):
                await store.save(message, signals)
    except Exception as exc:
        logger.warning("Could not record knowledge gaps (%s)", type(exc).__name__)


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
    mode: str | None = None,
    document: str | None = None,
    gap_store=None,
) -> AsyncIterator[str]:
    conversation_id = conversation_id or str(uuid4())
    yield _event({"type": "start", "message_id": str(uuid4()),
                  "conversation_id": conversation_id})
    question = message  # `message` is reused for graph messages below
    has_text = False
    # Text of the finished model steps, and of the current one.
    kept, step = "", ""
    started = {}
    active_tools: dict[str, str] = {}
    try:
        if regenerate:
            await drop_last_turn(graph, _config(conversation_id, user_id), message)
        async for kind, data in graph.astream(
            _turn(message, model, mode, document),
            {**_config(conversation_id, user_id), **graph_run()},
            stream_mode=["messages", "updates", "custom"],
        ):
            if kind == "custom":  # tool frames from the plan and verify nodes
                if data["type"] == "replace":  # the current step's text was withdrawn or rewritten
                    if step == data["text"]:
                        continue
                    step = data["text"]
                    has_text = bool(kept + step)
                    data = {**data, "text": kept + step}
                yield _event(data)
                continue
            if kind == "messages":
                chunk, meta = data
                if not (
                    isinstance(chunk, AIMessageChunk)
                    and meta.get("langgraph_node") == "llm"
                ):
                    continue
                text = chunk.text
                if text:
                    if not has_text:
                        event("first_token")
                    has_text = True
                    step += text
                    yield _event({"type": "delta", "text": text})
                continue

            if kind != "updates" or not isinstance(data, dict):
                continue

            for message in [m for node in ("plan", "llm") for m in (data.get(node) or {}).get("messages", [])]:
                if not isinstance(message, AIMessage):
                    continue
                for call in message.tool_calls:
                    call_id = str(call["id"])
                    name = str(call["name"])
                    active_tools[call_id] = name
                    started[call_id] = time.monotonic()
                    event("tool_start", tool=name if name in TOOLS else "other")
                    yield _event({
                        "type": "tool_start",
                        "call_id": call_id,
                        "name": name,
                        "input": _tool_output(call.get("args", {})),
                    })

            if "tools" in data:
                kept, step = kept + step, ""
            for message in data.get("tools", {}).get("messages", []):
                if not isinstance(message, ToolMessage):
                    continue
                call_id = str(message.tool_call_id)
                name = message.name or active_tools.get(call_id, "tool")
                failed = message.status == "error"
                now = time.monotonic()
                event("tool_result", tool=name if name in TOOLS else "other", failed=failed,
                      duration_ms=round((now - started.pop(call_id, now)) * 1000, 2))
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
        event("stream_error", error_type=type(exc).__name__)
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
    else:
        try:
            async with asyncio.timeout(3):
                state = await graph.aget_state(_config(conversation_id, user_id))
                unseen = unseen_citations(state.values.get("messages", []))
        except Exception:
            unseen = []
        if unseen:
            # ponytail: shown live only; store it with the message if reloads need it.
            event("unseen_citations", count=len(unseen))
            logger.warning("Answer cites %d unseen passages", len(unseen))
            yield _event({"type": "delta", "text":
                          "\n\n> ⚠️ Références citées sans avoir été consultées dans cette conversation, à vérifier : "
                          + ", ".join(f"`{c}`" for c in unseen)})
    # Before "done": clients disconnect on it, which would cancel the save.
    await record_gaps(graph, gap_store, question, conversation_id, user_id)
    event("stream_done")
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
            for key, name in (("plan", "plan_research"), ("verification", "verify_citations")):
                if output := message.response_metadata.get(key):
                    reply["tools"].append({"id": f"{key}-{message.id}", "name": name, "input": {},
                                           "state": "complete", "output": output})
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
