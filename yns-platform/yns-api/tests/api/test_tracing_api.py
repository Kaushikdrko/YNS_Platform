"""Traces of real routes: no student text, and one trace from the API to the worker.

The database and the Gemini client are faked in conftest.py.
"""

import base64
import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from firebase_admin import auth as firebase_auth
from google.genai.errors import APIError
from starlette.websockets import WebSocketDisconnect

from app import tracing, worker
from app.api.resume import router as resume
from app.core.schemas.student import ResumeFacts
from app.dependencies import get_current_student
from app.main import app
from app.routers import auth_otp
from app.services import gemini_client, scoring_queue

# Unique, so a leak shows which input it came from.
ANSWER = "MARKER-ANSWER-7f3a"
RESUME = "MARKER-RESUME-91bc"
SEARCH = "MARKER-SEARCH-c04e"
TOKEN = "MARKER-TOKEN-55da"
EMAIL = "marker-email-e812@example.org"
HEADER = "MARKER-HEADER-2b6f"
ERROR = "MARKER-ERROR-aa17"
MARKERS = (ANSWER, RESUME, SEARCH, TOKEN, EMAIL, HEADER, ERROR)
CALLER_TRACE = "0af7651916cd43dd8448eb211c80319c"
BROWSER = {
    "traceparent": f"00-{CALLER_TRACE}-b7ad6b7169203331-01",
    "tracestate": f"vendor={HEADER}",
    "baggage": f"user={HEADER}",
    "user-agent": HEADER,
}


@pytest.fixture(params=["file", "log"])
def traced(request, monkeypatch, tmp_path, database):
    mode = request.param
    path = tmp_path / "spans.jsonl"
    monkeypatch.setenv("TRACING", mode)
    monkeypatch.setenv("TRACE_FILE", str(path))
    written = []
    if mode == "log":
        # Only what the exporter writes: the app's own log lines share stdout.
        stdout = SimpleNamespace(write=written.append, flush=lambda: None)
        monkeypatch.setattr(tracing, "sys", SimpleNamespace(stdout=stdout))
    tracing.setup(app, "yns-api", database)

    def raw():
        """Everything written, whole lines and all."""
        tracing.flush()
        return "".join(written) if mode == "log" else path.read_text()

    def spans():
        return [json.loads(line) for line in raw().splitlines()]

    yield SimpleNamespace(spans=spans, raw=raw)
    tracing.shutdown()


def use_the_app(client, session_id, ai, database, monkeypatch):
    """Sends every marker through real routes, successfully and not."""
    turns = f"/api/sessions/{session_id}/turns"
    body = {"turn_index": 0, "answer_text": ANSWER, "base_version": 0}
    assert client.post(turns, json=body, headers=BROWSER).status_code == 200
    ai.errors.append(APIError(400, {"error": {"message": ERROR}}))
    assert client.post(f"{turns}/0/evaluate", headers=BROWSER).status_code == 502
    assert client.post(f"{turns}/0/evaluate").status_code == 200

    # A database error that quotes the answer, as Postgres does in its DETAIL line.
    # Not through the engine, whose spans would hold this statement and its markers.
    with closing(sqlite3.connect(database.url.database)) as connection, connection:
        connection.execute(
            "create trigger refuse before insert on interview_turns"
            f" begin select raise(abort, '{ERROR} DETAIL: {ANSWER}'); end"
        )
    response = client.post(turns, json={**body, "turn_index": 1})
    assert response.status_code == 500

    client.get(f"/api/sessions/?q={SEARCH}", headers=BROWSER)
    client.get(f"/api/sessions/{SEARCH}?q={SEARCH}")

    # A resume, through the real parser to Gemini, then into a statement that fails.
    pdf = {"id": "r1", "file_name": "r.pdf", "mime_type": "application/pdf"}
    monkeypatch.setattr(resume, "download_resume_bytes", lambda *_args: (pdf, RESUME.encode()))
    received = []

    def read_resume(*, contents, **_kwargs):
        received.append(contents[0].inline_data.data)
        parsed = ResumeFacts(raw_text=RESUME)
        return SimpleNamespace(parsed=parsed, usage_metadata=None)

    provider = SimpleNamespace(models=SimpleNamespace(generate_content=read_resume))
    monkeypatch.setattr(gemini_client, "get_genai_client", lambda: provider)
    response = client.post("/api/resume/parse")
    assert response.status_code == 500 and "database error" in response.json()["detail"]

    # A crash whose message quotes the resume.
    def crash(*, contents, **_kwargs):
        received.append(contents[0].inline_data.data)
        raise RuntimeError(f"{RESUME} {ERROR}")

    provider.models.generate_content = crash
    assert client.post("/api/resume/parse").status_code == 500
    assert received == [RESUME.encode()] * 2

    # An email, bound to a statement SQLite cannot run.
    def unknown(*_args, **_kwargs):
        raise firebase_auth.UserNotFoundError(ERROR)

    monkeypatch.setattr(auth_otp.firebase_auth, "get_user_by_email", unknown)
    monkeypatch.setattr(auth_otp, "get_firebase_app", lambda: None)
    response = client.post("/api/auth/otp/start", json={"email": EMAIL, "password": TOKEN})
    assert response.status_code == 500

    def refuse(*_args, **_kwargs):
        raise firebase_auth.InvalidIdTokenError(f"{TOKEN} {ERROR}")

    monkeypatch.delitem(app.dependency_overrides, get_current_student)
    monkeypatch.setattr(firebase_auth, "verify_id_token", refuse)
    monkeypatch.setattr("app.middleware.auth.get_firebase_app", lambda: None)
    response = client.get("/api/sessions/stats", headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 401


def test_spans_hold_no_student_text(traced, client, session_id, ai, database, monkeypatch):
    use_the_app(client, session_id, ai, database, monkeypatch)

    spans = traced.spans()
    raw = traced.raw()

    for marker in (*MARKERS, base64.b64encode(RESUME.encode()).decode()):
        assert marker.lower() not in raw.lower()
    # The failures really were traced.
    names = {span["name"] for span in spans}
    assert {"gemini.attempt", "connect", "SELECT", "INSERT", "POST /api/resume/parse"} <= names
    assert "POST /api/auth/otp/start" in names
    assert any(span["name"] == "INSERT" and span["status"] == "ERROR" for span in spans)
    crashed = [span["attributes"]["yns.error"] for span in spans if "yns.error" in span["attributes"]]
    assert any("RuntimeError" in error and "in crash" in error for error in crashed)


def test_without_cleaning_the_text_would_be_there(traced, client, session_id, ai, database, monkeypatch):
    """Shows the test above can fail: the same requests, exported as recorded."""
    monkeypatch.setattr(tracing, "_clean", lambda span: json.loads(span.to_json()))

    use_the_app(client, session_id, ai, database, monkeypatch)
    raw = traced.raw()

    # What instrumentation records by itself: URLs and database error messages.
    for marker in (ANSWER, SEARCH, ERROR):
        assert marker in raw


def test_a_browser_cannot_choose_the_trace(traced, client):
    client.get("/api/health", headers=BROWSER)

    (span,) = traced.spans()
    assert span["trace_id"] != CALLER_TRACE
    assert span["parent_span_id"] is None
    assert {"yns.thread_wait_ms", "yns.threads_in_use", "yns.threads_waiting"} <= set(span["attributes"])


def test_a_rejected_websocket_cannot_choose_the_trace(traced, client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/health", headers=BROWSER):
            pass

    (span,) = traced.spans()
    assert span["trace_id"] != CALLER_TRACE
    assert span["parent_span_id"] is None


def test_the_worker_continues_the_apis_trace(traced, client, session_id, database, monkeypatch):
    monkeypatch.setattr(scoring_queue, "settings", replace(
        scoring_queue.settings,
        scoring_mode="queue",
        scoring_queue="projects/p/locations/l/queues/scoring",
        scoring_worker_url="https://worker.example.org",
        scoring_caller_account="caller@example.org",
    ))
    sent = []

    def post(_url, *, json, **_kwargs):
        sent.append(json["task"]["httpRequest"])
        return SimpleNamespace(ok=True)

    monkeypatch.setattr(scoring_queue, "_get_session", lambda: SimpleNamespace(post=post))
    body = {"turn_index": 0, "answer_text": ANSWER, "base_version": 0}
    client.post(f"/api/sessions/{session_id}/turns", json=body, headers=BROWSER)
    # Finishing queues the answer from the scoring thread pool.
    client.post(f"/api/sessions/{session_id}/finish", json={"answer": None}, headers=BROWSER)
    (task,) = sent
    assert set(task["headers"]) == {"Content-Type", "traceparent"}

    # The worker is its own process in deployment, with its own provider.
    tracing.shutdown()
    tracing.setup(worker.app, "yns-worker", database, trust_caller=True)
    delivered = TestClient(worker.app).post(
        "/tasks/score",
        content=base64.b64decode(task["body"]),
        headers={**task["headers"], "baggage": f"user={HEADER}"},
    )
    assert delivered.status_code == 200

    spans = traced.spans()
    (request,) = [s for s in spans if s["name"].endswith("/{session_id}/finish")]
    (scored,) = [s for s in spans if s["name"] == "POST /tasks/score"]
    (attempt,) = [s for s in spans if s["name"] == "gemini.attempt"]
    chain = [attempt, scored, request]
    assert [s["service"] for s in chain] == ["yns-worker", "yns-worker", "yns-api"]
    assert [s["parent_span_id"] for s in chain] == [scored["span_id"], request["span_id"], None]
    assert {s["trace_id"] for s in chain} == {request["trace_id"]}
    assert request["trace_id"] != CALLER_TRACE
    assert HEADER not in traced.raw()


def test_tracing_is_off_unless_asked(client):
    assert tracing.start_request() is None
    assert not isinstance(app.middleware_stack, tracing._IncomingContext)
    assert gemini_client.tracing._tracer is None
