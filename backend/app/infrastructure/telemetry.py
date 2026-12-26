"""Only emit operational fields. Never serialize request bodies, graph state or exceptions."""
import json
import logging
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID, uuid4

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import StatusCode
from starlette.datastructures import Headers, MutableHeaders

_current = ContextVar("diagnostic", default=None)
TOOLS = {"web_search", "search_official_sources", "fetch_web_page", "read_legal_document",
         "lookup_legal_reference", "search_legal_documents", "trace_article_history", "prepare_letter"}


@contextmanager
def tracing():
    provider = TracerProvider(resource=Resource.create({"service.name": "harvey-backend"}),
                              shutdown_on_exit=False)
    if os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"):
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    try:
        yield provider.get_tracer("harvey")
    finally:
        provider.shutdown()


def event(stage, **fields):
    state = _current.get()
    if state is None:
        return
    span = state["span"]
    elapsed = round((time.monotonic() - state["start"]) * 1000, 2)
    if stage == "stream_error":
        state["outcome"] = "error"
    elif stage == "stream_done" and state["outcome"] != "error":
        state["outcome"] = "ok"
    if span:
        span.add_event(stage, attributes=fields)
    record = dict(source="harvey", service="backend", request_id=state["id"],
                  event=stage, elapsed_ms=elapsed, **fields)
    if span:
        record["trace_id"] = format(span.get_span_context().trace_id, "032x")
    logging.getLogger("uvicorn.error").info(json.dumps(record, separators=(",", ":")))


def graph_run():
    if _current.get() is None:
        return {}
    run = uuid4()
    event("graph_start", run_id=str(run))
    return {"run_id": run}


class RequestTelemetry:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        try:
            rid = UUID(Headers(scope=scope).get("x-request-id", ""))
            if rid.version != 4:
                raise ValueError
        except ValueError:
            rid = uuid4()
        tracer = getattr(scope["app"].state, "tracer", None)
        span = tracer.start_span("http.request") if tracer else None
        state = dict(id=str(rid), start=time.monotonic(), span=span, outcome="interrupted")
        token = _current.set(state)
        status = 0

        async def forward(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = str(rid)
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                if status >= 400:
                    state["outcome"] = "error"
                elif scope["path"] != "/v1/chat/stream":
                    state["outcome"] = "ok"

        try:
            await self.app(scope, receive, forward)
        except Exception as exc:
            state["outcome"] = "error"
            event("exception", error_type=type(exc).__name__)
            raise
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            event("request", route=route, status=status, outcome=state["outcome"])
            if span:
                span.update_name(route)
                span.set_attribute("http.response.status_code", status)
                if state["outcome"] != "ok":
                    span.set_status(StatusCode.ERROR)
                span.end()
            _current.reset(token)


class RetrievalTelemetry:
    def __init__(self, inner, metrics):
        self.inner = inner
        self.metrics = metrics

    async def search(self, *args, **kwargs):
        start = time.monotonic()
        hits = -1
        try:
            result = await self.inner.search(*args, **kwargs)
            hits = len(result)
            return result
        finally:
            event("retrieval", hits=hits, circuit=self.metrics.inner.state,
                  duration_ms=round((time.monotonic() - start) * 1000, 2))
