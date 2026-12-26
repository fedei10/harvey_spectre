import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from app.api.auth import current_user
from app.api.v1.admin import get_monitoring, get_store
from app.infrastructure.monitoring import Monitoring
from app.main import app
from app.services import turns

ID = "609a4e1b-c8ab-4815-941a-871fe6446df2"
PATHS = ("overview", "logs", f"logs/{ID}", "feedback", "gaps", "activity?user=u", "system")


def loki(handler):
    return Monitoring("http://loki", "http://prom", httpx.MockTransport(handler))


@pytest.fixture
def client():
    yield httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_every_route_refuses_visitors_and_ordinary_users(client):
    store = AsyncMock()
    app.dependency_overrides[get_store] = lambda: store
    for path in PATHS:
        assert (await client.get(f"/v1/admin/{path}")).status_code == 401
    app.dependency_overrides[current_user] = lambda: {"id": "u", "role": "user"}
    for path in PATHS:
        assert (await client.get(f"/v1/admin/{path}")).status_code == 403
    assert not store.mock_calls


@pytest.mark.anyio
async def test_admin_reads_logs_and_a_log_outage_keeps_the_overview(client):
    asked = []

    def answer(request):
        asked.append(request.url.params["query"])
        lines = [[str(stamp), json.dumps({"event": "request", "request_id": ID})] for stamp in (1, 2)]
        return httpx.Response(200, json={"data": {"result": [{"values": [*lines, ["3", "not json"]]}]}})

    app.dependency_overrides[current_user] = lambda: {"id": "a", "role": "admin"}
    app.dependency_overrides[get_monitoring] = lambda: loki(answer)
    listed = (await client.get("/v1/admin/logs?view=failures")).json()["items"]
    assert [e["ts"] for e in listed] == ["2", "1"]
    assert [e["ts"] for e in (await client.get(f"/v1/admin/logs/{ID}")).json()["items"]] == ["1", "2"]
    assert ID in asked[-1]
    assert (await client.get('/v1/admin/logs/x"} or {job="other')).status_code == 422
    assert (await client.get("/v1/admin/logs?view=other")).status_code == 422

    store = AsyncMock()
    store.overview.return_value, store.gaps.return_value = {"usage": {}}, [1, 2]
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_monitoring] = lambda: loki(lambda _: httpx.Response(500))
    assert (await client.get("/v1/admin/overview")).json() == {"usage": {}, "tools": None, "gaps": 2}
    assert (await client.get("/v1/admin/logs")).status_code == 503


async def frames(*events):
    for event in events:
        yield f"data: {json.dumps(event)}\n\n"


@pytest.mark.anyio
async def test_a_turn_is_recorded_without_its_content():
    store = AsyncMock()
    check = {"type": "tool_result", "name": "verify_citations", "error": None,
             "output": {"checked": 3, "flagged": [{"claim": "secret"}]}}
    events = [{"type": "delta", "text": "secret"}, {"no": "type"}, {"type": "tool_result", "name": "web_search", "error": "x", "output": None},
              check, {"type": "done"}]
    out = [f async for f in turns.recorded(frames(*events), store, mode=None, document=True)]
    await asyncio.gather(*turns._pending)
    turn = store.save.await_args.args[0]
    assert len(out) == 5 and "secret" not in str(turn)
    assert (turn["outcome"], turn["tools"], turn["tool_errors"], turn["claims_checked"], turn["claims_flagged"]) == ("ok", 1, 1, 3, 1)

    [f async for f in turns.recorded(frames({"type": "error"}, {"type": "done"}), store, mode="research", document=False)]
    stopped = turns.recorded(frames({"type": "delta"}, {"type": "done"}), store, mode=None, document=False)
    await anext(stopped)
    await stopped.aclose()
    await asyncio.gather(*turns._pending)
    assert [c.args[0]["outcome"] for c in store.save.await_args_list] == ["ok", "error", "interrupted"]
