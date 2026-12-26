"""OpenTelemetry tracing, off unless ``TRACING`` is ``file`` or ``log``.

Spans must never hold student text. Instrumentation records URLs, exception
messages and database errors that can quote values, so nothing is written as it was
recorded: ``_clean`` builds each line from what is listed here, and anything new
is dropped until someone adds it.
"""

import json
import logging
import os
import re
import sys
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Any

import anyio.to_thread
from fastapi import FastAPI
from opentelemetry import propagate, trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from sqlalchemy import Engine

from app.log_config import describe_exception

logger = logging.getLogger(__name__)

# Our attribute names. The OpenTelemetry names for AI calls are still changing.
THREAD_WAIT_MS = "yns.thread_wait_ms"
THREAD_HOPS = "yns.thread_hops"
THREADS_IN_USE = "yns.threads_in_use"
THREADS_WAITING = "yns.threads_waiting"
ERROR = "yns.error"
DB_TABLE = "yns.db.table"
GEMINI_SPAN = "gemini.attempt"
# From the fields of the ``ai_attempt`` log line.
GEMINI_ATTRIBUTES = {
    field: f"yns.ai.{field}"
    for field in (
        "task", "model", "prompt_version", "attempt", "result", "error_type", "status_code",
        "input_tokens", "cached_tokens", "output_tokens", "thought_tokens", "place_wait_ms",
    )
}

# Read to find the table, and never written.
_STATEMENTS = ("db.statement", "db.query.text")
_ALLOWED = {
    "http.method", "http.request.method", "http.route", "http.status_code",
    "http.response.status_code", "db.system", "db.system.name",
    THREAD_WAIT_MS, THREAD_HOPS, THREADS_IN_USE, THREADS_WAITING, ERROR,
    *GEMINI_ATTRIBUTES.values(),
}
_SQL_SPANS = {
    "connect", "SELECT", "INSERT", "UPDATE", "DELETE", "WITH", "BEGIN", "COMMIT",
    "ROLLBACK", "CREATE", "ALTER", "DROP", "PRAGMA",
}
_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
_TABLE = re.compile(r'\b(?:from|into|update|join)\s+(?:public\.)?"?(\w+)', re.IGNORECASE)


def _table(attributes: Any) -> str | None:
    """The first of the app's own tables that a statement names."""
    statement = " ".join(str(attributes[key]) for key in _STATEMENTS if key in attributes)
    return next((name for name in _TABLE.findall(statement) if name in _tables), None)


def _name(span: ReadableSpan, attributes: dict[str, Any]) -> str:
    scope = span.instrumentation_scope.name if span.instrumentation_scope else ""
    if span.name == GEMINI_SPAN and scope == __name__:
        return GEMINI_SPAN
    if scope.endswith(".sqlalchemy"):
        first = span.name.split(" ", 1)[0]
        operation = first if first == "connect" else first.upper()
        return operation if operation in _SQL_SPANS else "SQL"
    if span.kind == trace.SpanKind.SERVER:
        method = attributes.get("http.method") or attributes.get("http.request.method")
        method = method if method in _METHODS else "HTTP"
        route = attributes.get("http.route")
        return f"{method} {route}" if route else method
    return span.name if re.fullmatch(r"BackgroundTask \w+", span.name) else "span"


def _clean(span: ReadableSpan) -> dict[str, Any]:
    """One span as it is written. Status descriptions and links are never read."""
    attributes = {key: value for key, value in (span.attributes or {}).items() if key in _ALLOWED}
    table = _table(span.attributes or {})
    if table:
        attributes[DB_TABLE] = table
    line = {
        "trace_id": f"{span.context.trace_id:032x}",
        "span_id": f"{span.context.span_id:016x}",
        "parent_span_id": f"{span.parent.span_id:016x}" if span.parent else None,
        "service": span.resource.attributes.get("service.name"),
        "name": _name(span, attributes),
        "kind": span.kind.name,
        "start_ns": span.start_time,
        "duration_ms": round((span.end_time - span.start_time) / 1e6, 3),
        "status": span.status.status_code.name,
        "attributes": attributes,
    }
    # Of an event, only the type of an exception.
    errors = [
        str(event.attributes.get("exception.type"))
        for event in span.events
        if event.name == "exception" and event.attributes
    ]
    if errors:
        line["exceptions"] = errors
    return line


class _FileExporter(SpanExporter):
    def __init__(self, path: str) -> None:
        self.path = path

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        try:
            lines = "".join(json.dumps(_clean(span)) + "\n" for span in spans)
            with open(self.path, "a", encoding="utf-8") as file:
                file.write(lines)
        except Exception as exc:
            logger.warning("trace_export_failed", exc_info=exc)
            return SpanExportResult.FAILURE
        return SpanExportResult.SUCCESS


class _LogExporter(SpanExporter):
    """One log line per span on stdout, which Cloud Run keeps. ``event`` marks it."""

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        try:
            for span in spans:
                line = {"severity": "INFO", "event": "trace_span", **_clean(span)}
                # One write a line, so that threads don't split each other's.
                sys.stdout.write(json.dumps(line) + "\n")
            sys.stdout.flush()
        except Exception as exc:
            logger.warning("trace_export_failed", exc_info=exc)
            return SpanExportResult.FAILURE
        return SpanExportResult.SUCCESS


class _IncomingContext:
    """Drops a caller's trace headers before the instrumentation reads them."""

    def __init__(self, app: Any, trusted: bool) -> None:
        self.app = app
        self.dropped = {b"tracestate", b"baggage"} | (set() if trusted else {b"traceparent"})

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] in ("http", "websocket"):
            headers = [item for item in scope["headers"] if item[0].lower() not in self.dropped]
            scope = {**scope, "headers": headers}
        await self.app(scope, receive, send)


class _Request:
    """One request's waits for the shared thread pool."""

    def __init__(self) -> None:
        self.span = trace.get_current_span()
        self.waited = 0.0
        self.hops = 0
        self.recorded = False
        self.token: Token | None = None


_request_var: ContextVar[_Request | None] = ContextVar("traced_request", default=None)
_provider: TracerProvider | None = None
_tracer: trace.Tracer | None = None
_apps: list[FastAPI] = []
_tables: frozenset[str] = frozenset()
_run_sync = anyio.to_thread.run_sync


async def _timed_run_sync(func, *args, **kwargs):
    """``anyio.to_thread.run_sync``, timing how long ``func`` waited to start.

    FastAPI runs each sync dependency, endpoint and response check this way, so a
    request can wait several times. A call with its own limiter isn't waiting
    for the shared pool and is not counted.
    """
    request = _request_var.get()
    if request is None or request.recorded or kwargs.get("limiter") is not None:
        return await _run_sync(func, *args, **kwargs)
    queued = time.perf_counter()
    started: list[float] = []

    def start(*values):
        started.append(time.perf_counter())
        return func(*values)

    try:
        return await _run_sync(start, *args, **kwargs)
    finally:
        # Cancelled while still queued counts too.
        request.waited += (started[0] if started else time.perf_counter()) - queued
        request.hops += 1


def setup(app: FastAPI, service: str, engine: Engine, *, trust_caller: bool = False) -> None:
    """Instrument ``app`` if ``TRACING`` is ``file`` or ``log``; with ``off``, change nothing.

    Call it once the app's routes are added. ``trust_caller`` continues the
    trace in a ``traceparent`` header, which only the private worker may do.
    """
    global _provider, _tracer, _tables
    mode = os.getenv("TRACING", "") or "off"
    if mode == "off":
        return
    if mode not in ("file", "log"):
        raise RuntimeError("TRACING must be 'off', 'file' or 'log'.")
    path = os.getenv("TRACE_FILE", "")
    if mode == "file" and not path:
        raise RuntimeError("TRACING=file also needs TRACE_FILE.")

    if _provider is None:
        # Here, because app.database needs DATABASE_URL and not every caller of
        # this module has one.
        from app import models  # noqa: F401  (fills the metadata)
        from app.database import Base

        _tables = frozenset(table.name for table in Base.metadata.tables.values())
        # By default a header that says "not sampled" records nothing, and in the
        # cloud Google's front end may set that on the way to the worker.
        _provider = TracerProvider(
            resource=Resource({"service.name": service}),
            sampler=ALWAYS_ON if mode == "log" else None,
        )
        if mode == "log":
            # As each span ends: Cloud Run may stop the CPU between requests, so a
            # batch waiting in the background could arrive late or never.
            processor = SimpleSpanProcessor(_LogExporter())
        else:
            # A large queue, so a load test doesn't drop spans.
            processor = BatchSpanProcessor(
                _FileExporter(path), max_queue_size=65536, schedule_delay_millis=1000,
            )
        _provider.add_span_processor(processor)
        _tracer = _provider.get_tracer(__name__)
        # No baggage.
        propagate.set_global_textmap(TraceContextTextMapPropagator())
        SQLAlchemyInstrumentor().instrument(engine=engine, tracer_provider=_provider)
        anyio.to_thread.run_sync = _timed_run_sync

    FastAPIInstrumentor.instrument_app(app, tracer_provider=_provider, exclude_spans=["receive", "send"])
    instrumented = app.build_middleware_stack
    app.build_middleware_stack = lambda: _IncomingContext(instrumented(), trust_caller)
    app.middleware_stack = None
    # uvicorn ends a process in a way that skips the exporter's own flush.
    app.router.on_shutdown.append(flush)
    _apps.append(app)


def flush() -> None:
    if _provider is not None:
        _provider.force_flush()


def shutdown() -> None:
    """Undo ``setup``. For tests."""
    global _provider, _tracer
    if _provider is None:
        return
    for app in _apps:
        FastAPIInstrumentor.uninstrument_app(app)
        del app.build_middleware_stack
        app.middleware_stack = None
        app.router.on_shutdown.remove(flush)
    _apps.clear()
    SQLAlchemyInstrumentor().uninstrument()
    anyio.to_thread.run_sync = _run_sync
    _provider.shutdown()
    _provider = _tracer = None


def start_request() -> _Request | None:
    """Call on arrival, on the event loop."""
    if _provider is None:
        return None
    request = _Request()
    pool = anyio.to_thread.current_default_thread_limiter().statistics()
    request.span.set_attributes({
        THREADS_IN_USE: pool.borrowed_tokens,
        THREADS_WAITING: pool.tasks_waiting,
    })
    request.token = _request_var.set(request)
    return request


def record_thread_wait(request: _Request | None) -> None:
    """Call when the response starts. Later waits, as in background tasks, don't count."""
    if request is None or request.recorded:
        return
    request.recorded = True
    request.span.set_attributes({
        THREAD_WAIT_MS: round(request.waited * 1000, 3),
        THREAD_HOPS: request.hops,
    })


def record_error(request: _Request | None, exc: BaseException) -> None:
    if request is not None:
        request.span.set_attribute(ERROR, json.dumps(describe_exception(exc)))


def finish_request(request: _Request | None) -> None:
    if request is not None:
        # For a request that never got a response.
        record_thread_wait(request)
        _request_var.reset(request.token)


@contextmanager
def gemini_attempt() -> Iterator[trace.Span | None]:
    if _tracer is None:
        yield None
        return
    with _tracer.start_as_current_span(
        GEMINI_SPAN,
        kind=trace.SpanKind.CLIENT,
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        yield span


def describe_attempt(span: trace.Span | None, fields: dict[str, Any]) -> None:
    if span is None:
        return
    span.set_attributes({
        name: fields[field]
        for field, name in GEMINI_ATTRIBUTES.items()
        if fields.get(field) is not None
    })
    if fields.get("result") != "ok":
        span.set_status(trace.StatusCode.ERROR)


def add_trace_header(headers: dict[str, str]) -> None:
    """Let the worker continue this trace."""
    if _provider is None:
        return
    carrier: dict[str, str] = {}
    TraceContextTextMapPropagator().inject(carrier)
    if "traceparent" in carrier:
        headers["traceparent"] = carrier["traceparent"]
