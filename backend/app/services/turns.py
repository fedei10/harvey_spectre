"""One content-free row per answer, so analytics outlive the 24-hour logs."""
import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from contextlib import aclosing

logger = logging.getLogger(__name__)
_pending: set[asyncio.Task] = set()  # the loop only keeps weak references


async def _save(store, turn: dict) -> None:
    try:
        async with asyncio.timeout(10):
            await store.save(turn)
    except Exception as exc:
        logger.warning("Could not record the turn (%s)", type(exc).__name__)


def _observe(turn: dict, frame: str, elapsed: int, failed: bool) -> bool:
    event = json.loads(frame.removeprefix("data: "))
    match event["type"]:
        case "delta" if turn["first_token_ms"] is None:
            turn["first_token_ms"] = elapsed
        case "tool_result" if event["name"] == "verify_citations":
            output = event["output"]
            turn["claims_checked"] = output["checked"]  # 0: the check was unavailable
            turn["claims_flagged"] = len(output["flagged"])
        case "tool_result" if event["name"] != "plan_research":
            turn["tools"] += 1
            turn["tool_errors"] += bool(event["error"])
        case "error":
            return True
        case "done":
            turn["outcome"] = "error" if failed else "ok"
    return failed


async def recorded(stream: AsyncIterator[str], store, *, mode: str | None, document: bool) -> AsyncIterator[str]:
    """Pass SSE frames through and save what they say about the turn."""
    started = time.monotonic()
    turn = {"outcome": "interrupted", "mode": mode or "chat", "document": document, "first_token_ms": None,
            "tools": 0, "tool_errors": 0, "claims_checked": None, "claims_flagged": None}

    def elapsed() -> int:
        return round((time.monotonic() - started) * 1000)

    failed = False
    try:
        async with aclosing(stream) as frames:
            async for frame in frames:
                try:
                    failed = _observe(turn, frame, elapsed(), failed)
                except Exception as exc:  # watching must never break the answer
                    logger.warning("Could not read a stream frame (%s)", type(exc).__name__)
                yield frame
    finally:
        # A task: the client has often gone, which cancels this generator.
        if store is not None:
            task = asyncio.create_task(_save(store, {**turn, "duration_ms": elapsed()}))
            _pending.add(task)
            task.add_done_callback(_pending.discard)
