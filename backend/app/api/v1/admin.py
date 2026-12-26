"""Administration: figures, logs, ratings, gaps and service state. Read-only."""
import asyncio
import time
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.api.auth import require_admin
from app.core.config import settings
from app.core.data_config import ElasticsearchSettings
from app.infrastructure.monitoring import Monitoring, MonitoringUnavailable
from app.infrastructure.providers.freellm_api import get_available_models

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])
Days = Annotated[int, Query(ge=1, le=90)]


def get_store(request: Request):
    store = getattr(request.app.state, "admin", None)
    if store is None:
        raise HTTPException(503, "Analytics storage is not configured.")
    return store


def get_monitoring() -> Monitoring:
    return Monitoring(settings.LOKI_URL, settings.PROMETHEUS_URL)


Store = Annotated[Any, Depends(get_store)]
Monitor = Annotated[Monitoring, Depends(get_monitoring)]


@router.get("/overview")
async def overview(store: Store, monitoring: Monitor, days: Days = 30):
    try:
        tools = await monitoring.tools()
    except MonitoringUnavailable:
        tools = None
    return {**await store.overview(days), "tools": tools, "gaps": len(await store.gaps(days, 200))}


@router.get("/logs")
async def logs(monitoring: Monitor, view: Literal["requests", "failures", "incidents"] = "requests",
               before: Annotated[int | None, Query(gt=0)] = None, limit: Annotated[int, Query(ge=1, le=200)] = 50):
    """Newest first, over the 24 hours before `before` (nanoseconds)."""
    try:
        return {"items": await monitoring.events(view, before or time.time_ns(), limit)}
    except MonitoringUnavailable as exc:
        raise HTTPException(503, "Logs are unavailable.") from exc


@router.get("/logs/{request_id}")
async def trace(request_id: UUID, monitoring: Monitor):
    try:
        return {"items": await monitoring.trace(str(request_id), time.time_ns())}
    except MonitoringUnavailable as exc:
        raise HTTPException(503, "Logs are unavailable.") from exc


@router.get("/feedback")
async def feedback(store: Store, rating: Literal["up", "down"] | None = None,
                   limit: Annotated[int, Query(ge=1, le=1000)] = 20, offset: Annotated[int, Query(ge=0)] = 0):
    return await store.feedback({"up": 1, "down": -1}.get(rating), limit, offset)


@router.get("/gaps")
async def gaps(store: Store, days: Days = 30, limit: Annotated[int, Query(ge=1, le=1000)] = 100):
    return {"items": await store.gaps(days, limit)}


@router.get("/activity")
async def activity(store: Store, user: Annotated[list[str], Query(max_length=100)]):
    return {"items": await store.activity(user)}


async def _check(name: str, probe) -> dict:
    started = time.monotonic()
    try:
        async with asyncio.timeout(5):
            count, error = await probe, None
    except Exception as exc:  # only the error type: messages can hold hosts and keys
        count, error = None, type(exc).__name__
    return {"name": name, "ok": error is None, "count": count, "error": error, "ms": round((time.monotonic() - started) * 1000)}


@router.get("/system")
async def system(request: Request, monitoring: Monitor):
    state = request.app.state

    async def search():
        index = ElasticsearchSettings().ELASTICSEARCH_INDEX
        return (await state.elasticsearch.count(index=index))["count"]

    async def database():
        await get_store(request).ping()

    async def cache():
        limiter = getattr(state, "rate_limiter", None)
        if limiter is None or limiter.redis is None:
            raise RuntimeError
        await limiter.redis.ping()

    async def models():
        return len(await get_available_models())

    async def monitor():
        await monitoring.containers()

    probes = {"search": search(), "database": database(), "models": models(), "cache": cache(),
              "monitoring": monitor()}
    services = await asyncio.gather(*(_check(name, probe) for name, probe in probes.items()))
    try:
        containers = await monitoring.containers()
    except MonitoringUnavailable:
        containers = []
    metrics = getattr(state, "retrieval_metrics", None)
    retrieval = {**metrics.snapshot(), "circuit": metrics.inner.state} if metrics else None
    return {"checked_at": datetime.now().astimezone(), "services": services, "containers": containers,
            "retrieval": retrieval}
