"""The settings, thread wait, Gemini spans and what the exporter keeps."""

import json
import threading
import time
from types import SimpleNamespace

import anyio
import anyio.to_thread
import httpx
import pytest
from fastapi import BackgroundTasks, Depends, FastAPI
from google.genai.errors import APIError
from sqlalchemy import create_engine, text

from app import tracing
from app.middleware.request_context import RequestContextMiddleware
from app.services import gemini_client
from app.services.ai_errors import AITimeoutError

MARKER = "SYNTHETIC-STUDENT-MARKER-7f3a"


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    yield engine
    engine.dispose()


@pytest.fixture
def traced(monkeypatch, tmp_path, engine):
    """Turns tracing on. ``setup`` instruments an app and ``spans`` reads the file."""
    path = tmp_path / "spans.jsonl"
    monkeypatch.setenv("TRACING", "file")
    monkeypatch.setenv("TRACE_FILE", str(path))

    def spans():
        tracing.flush()
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    yield SimpleNamespace(
        setup=lambda app=None: tracing.setup(app or FastAPI(), "test", engine),
        spans=spans,
        path=path,
    )
    tracing.shutdown()


@pytest.mark.parametrize("value", [None, "", "off"])
def test_off_changes_nothing(monkeypatch, engine, value):
    if value is None:
        monkeypatch.delenv("TRACING", raising=False)
    else:
        monkeypatch.setenv("TRACING", value)
    app = FastAPI()
    before = dict(app.__dict__), anyio.to_thread.run_sync

    tracing.setup(app, "test", engine)

    assert (dict(app.__dict__), anyio.to_thread.run_sync) == before
    assert not engine.dispatch.before_cursor_execute
    assert tracing.start_request() is None
    with tracing.gemini_attempt() as span:
        assert span is None
    headers = {}
    tracing.add_trace_header(headers)
    assert headers == {}


@pytest.mark.parametrize(("mode", "path"), [("on", "spans"), ("FILE", "spans"), ("LOG", ""), ("file", "")])
def test_a_bad_setting_stops_the_app(monkeypatch, engine, mode, path):
    monkeypatch.setenv("TRACING", mode)
    monkeypatch.setenv("TRACE_FILE", path)

    with pytest.raises(RuntimeError):
        tracing.setup(FastAPI(), "test", engine)


def test_thread_wait_is_the_total_over_every_hop_when_the_pool_is_full(traced):
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)

    def dependency():
        time.sleep(0.1)

    @app.get("/slow")
    def slow(_=Depends(dependency)):
        time.sleep(0.1)
        return {}

    traced.setup(app)

    async def two_requests():
        anyio.to_thread.current_default_thread_limiter().total_tokens = 1
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            async with anyio.create_task_group() as group:
                group.start_soon(client.get, "/slow")
                await anyio.sleep(0.02)
                group.start_soon(client.get, "/slow")

    anyio.run(two_requests)
    first, second = sorted(
        (span for span in traced.spans() if span["name"] == "GET /slow"),
        key=lambda span: span["start_ns"],
    )

    assert first["attributes"]["yns.threads_in_use"] == 0
    assert second["attributes"]["yns.threads_in_use"] == 1
    # The dependency and the endpoint.
    assert second["attributes"]["yns.thread_hops"] == 2
    # The second waits behind the first's dependency (80 ms), then behind its
    # endpoint (100 ms) before running its own endpoint. The first hardly waits
    # before it starts, then 100 ms behind the second's dependency.
    assert second["attributes"]["yns.thread_wait_ms"] >= 150
    assert 70 <= first["attributes"]["yns.thread_wait_ms"] < 180


def test_waits_after_the_response_are_not_counted(traced):
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)

    @app.get("/later")
    def later(background: BackgroundTasks):
        background.add_task(time.sleep, 0.01)
        return {}

    traced.setup(app)

    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            await client.get("/later")

    anyio.run(request)

    (span,) = [span for span in traced.spans() if span["name"] == "GET /later"]
    assert span["attributes"]["yns.thread_hops"] == 1


def test_sql_spans_hold_the_operation_and_an_app_table_but_no_statement(traced, engine):
    traced.setup()
    statements = [
        f"select 1 /* outer /* inner */ {MARKER} */ from interview_turns",
        f"select $tag$ {MARKER} from interview_turns",
        f'select "{MARKER}" from public."interview_sessions"',
        f'select 1 from "{MARKER}"',
        "insert into session_reports values (:value)",
    ]
    with engine.connect() as connection:
        for statement in statements:
            # Most fail, and are traced all the same.
            try:
                connection.execute(text(statement), {"value": MARKER})
            except Exception:
                connection.rollback()

    spans = [span for span in traced.spans() if span["name"] != "connect"]

    assert [(span["name"], span["attributes"].get("yns.db.table")) for span in spans] == [
        ("SELECT", "interview_turns"),
        ("SELECT", "interview_turns"),
        ("SELECT", "interview_sessions"),
        ("SELECT", None),
        ("INSERT", "session_reports"),
    ]
    assert not any({"db.statement", "db.query.text"} & set(span["attributes"]) for span in spans)
    assert MARKER not in traced.path.read_text()


def test_names_events_links_and_status_descriptions_are_cleaned(traced):
    traced.setup()
    other = tracing._provider.get_tracer("some.library")
    with other.start_as_current_span(MARKER) as first:
        first.set_attribute("new.attribute", MARKER)
        first.add_event(MARKER, {"detail": MARKER})
        first.set_status(tracing.trace.Status(tracing.trace.StatusCode.ERROR, MARKER))
    link = tracing.trace.Link(first.get_span_context(), {"detail": MARKER})
    with pytest.raises(ValueError):
        with other.start_as_current_span("second", links=[link]):
            raise ValueError(MARKER)

    spans = traced.spans()

    assert [span["name"] for span in spans] == ["span", "span"]
    assert spans[1]["exceptions"] == ["ValueError"]
    assert MARKER not in traced.path.read_text()


@pytest.fixture
def provider(monkeypatch):
    """A fake Gemini client that runs whatever ``answer`` is."""
    fake = SimpleNamespace(answer=None)
    fake.models = SimpleNamespace(generate_content=lambda **_kwargs: fake.answer())
    monkeypatch.setattr(gemini_client, "get_genai_client", lambda: fake)
    monkeypatch.setattr(gemini_client, "FIRST_RETRY_DELAY", 0)
    return fake


def ask(**kwargs):
    return gemini_client.call_gemini(
        MARKER, MARKER, task="evaluate_answer", prompt_version="v1", model="a-model", **kwargs
    )


def test_each_gemini_attempt_has_a_span(traced, provider):
    traced.setup()
    usage = SimpleNamespace(
        prompt_token_count=11, cached_content_token_count=None,
        candidates_token_count=7, thoughts_token_count=2,
    )
    replies = [APIError(429, {"error": {"message": MARKER}}), SimpleNamespace(text=MARKER, usage_metadata=usage)]

    def answer():
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    provider.answer = answer
    ask()

    first, second = traced.spans()
    assert (first["name"], first["status"]) == ("gemini.attempt", "ERROR")
    for span in (first, second):
        # How long the attempt waited for a place under the cap.
        assert span["attributes"].pop("yns.ai.place_wait_ms") >= 0
    assert first["attributes"] == {
        "yns.ai.task": "evaluate_answer", "yns.ai.model": "a-model",
        "yns.ai.prompt_version": "v1", "yns.ai.attempt": 1, "yns.ai.result": "rate_limited",
        "yns.ai.error_type": "APIError", "yns.ai.status_code": 429,
    }
    assert second["attributes"] == {
        "yns.ai.task": "evaluate_answer", "yns.ai.model": "a-model",
        "yns.ai.prompt_version": "v1", "yns.ai.attempt": 2, "yns.ai.result": "ok",
        "yns.ai.input_tokens": 11, "yns.ai.output_tokens": 7, "yns.ai.thought_tokens": 2,
    }
    assert MARKER not in traced.path.read_text()


def test_an_abandoned_call_cannot_write_to_the_ended_span(traced, provider, caplog):
    traced.setup()
    release, finished = threading.Event(), threading.Event()
    seen = []

    def answer():
        span = tracing.trace.get_current_span()
        release.wait(5)
        seen.append((span.name, span.is_recording()))
        finished.set()

    provider.answer = answer
    with pytest.raises(AITimeoutError):
        ask(timeout_seconds=0.05, retry_temporary=False)
    (span,) = traced.spans()
    release.set()
    assert finished.wait(5)

    assert seen == [("gemini.attempt", False)]
    assert span["attributes"]["yns.ai.result"] == "timeout"
    assert span["duration_ms"] >= 40
    assert traced.spans() == [span]
    assert "ended span" not in caplog.text


def test_a_call_nested_in_a_provider_wait_stays_in_the_trace(traced, provider):
    traced.setup()
    provider.answer = lambda: SimpleNamespace(text="fine", usage_metadata=None)
    outer = tracing._provider.get_tracer("test")

    with outer.start_as_current_span("request") as parent:
        gemini_client.wait_for_provider_call(ask, 5)

    (attempt, _) = traced.spans()
    assert attempt["parent_span_id"] == f"{parent.get_span_context().span_id:016x}"


def test_a_failed_export_does_not_fail_the_call(traced, provider, monkeypatch, tmp_path, caplog):
    monkeypatch.setenv("TRACE_FILE", str(tmp_path / "missing" / "spans.jsonl"))
    traced.setup()
    provider.answer = lambda: SimpleNamespace(text="fine", usage_metadata=None)

    assert ask() == {"text": "fine"}
    tracing.flush()

    assert "trace_export_failed" in caplog.text


def test_log_mode_writes_each_span_to_stdout_as_it_ends(monkeypatch, engine, capsys):
    monkeypatch.setenv("TRACING", "log")
    monkeypatch.delenv("TRACE_FILE", raising=False)
    tracing.setup(FastAPI(), "test", engine)
    try:
        with tracing._provider.get_tracer("test").start_as_current_span("request"):
            pass
        # Read with no flush.
        (line,) = capsys.readouterr().out.splitlines()
    finally:
        tracing.shutdown()

    line = json.loads(line)
    assert (line["severity"], line["event"], line["service"]) == ("INFO", "trace_span", "test")


def test_a_failed_stdout_write_does_not_fail_the_call(monkeypatch, engine, provider, caplog):
    monkeypatch.setenv("TRACING", "log")
    tracing.setup(FastAPI(), "test", engine)
    provider.answer = lambda: SimpleNamespace(text="fine", usage_metadata=None)

    def closed(_text):
        raise OSError(MARKER)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(tracing, "sys", SimpleNamespace(stdout=SimpleNamespace(write=closed)))
            assert ask() == {"text": "fine"}
    finally:
        tracing.shutdown()

    assert "trace_export_failed" in caplog.text


def test_log_mode_records_a_trusted_header_that_says_not_sampled(monkeypatch, engine, capsys):
    monkeypatch.setenv("TRACING", "log")
    app = FastAPI()
    app.get("/task")(lambda: {})
    tracing.setup(app, "test", engine, trust_caller=True)
    header = {"traceparent": f"00-{'a' * 32}-{'b' * 16}-00"}

    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            await client.get("/task", headers=header)

    try:
        anyio.run(request)
        (line,) = capsys.readouterr().out.splitlines()
    finally:
        tracing.shutdown()

    assert json.loads(line)["trace_id"] == "a" * 32
