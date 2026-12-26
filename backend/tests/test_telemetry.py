import json
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
import pytest
from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
from pydantic import SecretStr

from app.api.auth import current_user
from app.api.dependencies import get_graph
from app.core.config import settings
from app.infrastructure.telemetry import tracing
from app.main import app


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [True, False])
async def test_stream_diagnostics(monkeypatch, fail):
    rid = str(uuid4())
    private = "private-legal-case"
    records = []

    class FakeGraph:
        async def astream(self, inputs, config, **kwargs):
            assert json.loads(config["configurable"]["thread_id"]) == [private, "cid"]
            assert str(config["run_id"]) == records[0]["run_id"]
            yield "updates", {"llm": {"messages": [AIMessage(content="", tool_calls=[
                {"id": "1", "name": "web_search", "args": {"query": private}}
            ])]}}
            yield "updates", {"tools": {"messages": [ToolMessage(content=private, tool_call_id="1")]}}
            yield "messages", (AIMessageChunk(content=private), {"langgraph_node": "llm"})
            if fail:
                raise TimeoutError(private)

    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: {"id": private})
    monkeypatch.setitem(app.dependency_overrides, get_graph, FakeGraph)
    monkeypatch.setattr(settings, "FREELLMAPI_API_KEY", SecretStr("fake"))
    with tracing() as tracer, patch("app.infrastructure.telemetry.logging.getLogger") as logger:
        logger.return_value.info.side_effect = lambda line: records.append(json.loads(line))
        monkeypatch.setattr(app.state, "tracer", tracer, raising=False)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/v1/chat/stream", headers={"X-Request-ID": rid},
                                         json={"message": private, "conversation_id": "cid"})
    assert response.status_code == 200 and response.headers["X-Request-ID"] == rid
    assert private not in json.dumps(records)
    assert all(r["request_id"] == rid for r in records)
    assert records[-1]["outcome"] == ("error" if fail else "ok")
    assert [r["event"] for r in records] == [
        "graph_start", "tool_start", "tool_result", "first_token",
        *(["stream_error"] if fail else []), "stream_done", "request",
    ]


@pytest.mark.asyncio
async def test_invalid_id_replaced():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/", headers={"X-Request-ID": "private"})
    assert UUID(response.headers["X-Request-ID"]).version == 4
