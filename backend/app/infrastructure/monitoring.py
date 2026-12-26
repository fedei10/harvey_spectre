"""Read the local Loki and Prometheus. Loki only holds the structured,
content-free events written by app.infrastructure.telemetry."""
import json

import httpx

VIEWS = {
    "requests": '| json event="event",route="route" | event="request" | route!~"/admin.*"',
    "failures": '| json event="event",outcome="outcome",status="status" | event="request" '
                '| (outcome=~"error|interrupted" or status >= 400)',
    "incidents": '| json event="event",failed="failed" '
                 '| (event=~"model_error|stream_error|exception|unseen_citations" or failed="true")',
}
SELECTOR = '{job="harvey"}'
DAY = 24 * 3600 * 10**9


class MonitoringUnavailable(Exception):
    pass


class Monitoring:
    def __init__(self, loki: str, prometheus: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._loki, self._prometheus, self._transport = loki.rstrip("/"), prometheus.rstrip("/"), transport

    async def _get(self, url: str, **params) -> list[dict]:
        try:
            async with httpx.AsyncClient(timeout=6, trust_env=False, transport=self._transport) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                return response.json()["data"]["result"]
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise MonitoringUnavailable(type(exc).__name__) from exc

    async def _lines(self, query: str, end: int, limit: int, direction: str) -> list[dict]:
        streams = await self._get(f"{self._loki}/loki/api/v1/query_range", query=query, start=str(end - DAY),
                                  end=str(end), limit=limit, direction=direction)
        events = []
        for stamp, line in (value for stream in streams for value in stream["values"]):
            try:
                events.append({"ts": stamp, **json.loads(line)})
            except ValueError:
                continue
        return sorted(events, key=lambda e: int(e["ts"]), reverse=direction == "backward")

    async def events(self, view: str, end: int, limit: int) -> list[dict]:
        return await self._lines(f"{SELECTOR} {VIEWS[view]}", end, limit, "backward")

    async def trace(self, request_id: str, now: int) -> list[dict]:
        """`request_id` must be a validated UUID: it goes into the query."""
        return await self._lines(f'{SELECTOR} |= "{request_id}"', now, 500, "forward")

    async def tools(self) -> list[dict]:
        rows = await self._get(f"{self._loki}/loki/api/v1/query", query=(
            f'sum by (tool, failed) (count_over_time({SELECTOR} | json event="event",tool="tool",failed="failed" '
            '| event="tool_result" [24h]))'))
        tools: dict[str, dict] = {}
        for row in rows:
            tool = tools.setdefault(row["metric"].get("tool", "other"), {"calls": 0, "failed": 0})
            count = int(float(row["value"][1]))
            tool["calls"] += count
            if row["metric"].get("failed") == "true":
                tool["failed"] += count
        return sorted(({"tool": name, **counts} for name, counts in tools.items()), key=lambda t: -t["calls"])

    async def containers(self) -> list[dict]:
        found: dict[str, dict] = {}
        for field, metric in (("memory", "harvey_container_memory_percent"), ("cpu", "harvey_container_cpu_percent")):
            for row in await self._get(f"{self._prometheus}/api/v1/query", query=metric):
                name = row["metric"].get("container", "")
                found.setdefault(name, {"name": name})[field] = float(row["value"][1])
        return sorted(found.values(), key=lambda c: c["name"])
