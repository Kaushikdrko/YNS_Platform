"""Revision endpoints and the private scoring worker against a faked provider."""

import base64
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Event, Lock
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.genai.errors import APIError
from sqlalchemy import func, select

from app import worker
from app.api.attempts import service
from app.api.sessions import scoring
from app.core.schemas.evaluation import TurnEvaluation
from app.database import SessionLocal
from app.dependencies import get_current_student
from app.main import app
from app.models import InterviewAttempt, InterviewSession, SessionReport
from app.services import scoring_queue
from app.services.session_store import get_report_for_session, get_turn, save_score

ORIGINAL = "I moved the signs."
REVISION = "I moved three signs before the doors opened."


def main_answer(client, session_id, text=ORIGINAL, index=0):
    response = client.post(
        f"/api/sessions/{session_id}/turns",
        json={"turn_index": index, "answer_text": text, "base_version": 0},
    )
    assert response.status_code == 200
    return response.json()


def base(session_id):
    return f"/api/sessions/{session_id}/turns/0/attempts"


def submit(client, session_id, text=REVISION, index=0):
    return client.post(
        f"/api/sessions/{session_id}/turns/{index}/attempts",
        json={"answer_text": text},
    )


def evaluate(score, quote=None):
    return TurnEvaluation(
        dimensions=[{"name": "specificity", "score": score, "rationale": "Explain the result.", "quote": quote}],
        overall=score, notable_strengths=[], notable_gaps=["Name who used the signs."],
    )


def score_original(session_id, *, score=2, quote=None, follow_up=None):
    save_score(
        get_turn(session_id, 0), evaluate(score, quote).model_dump(),
        **scoring.evaluation_provenance(follow_up),
    )


def finish(client, session_id):
    assert client.post(f"/api/sessions/{session_id}/finish").status_code == 200


def list_attempts(client, session_id):
    response = client.get(f"/api/sessions/{session_id}/attempts")
    assert response.status_code == 200
    return response.json()["attempts"]


def deliver(attempt_id):
    return TestClient(worker.app).post("/tasks/score-attempt", json={"attempt_id": attempt_id})


def attempt_row(attempt_id):
    with SessionLocal() as db:
        return db.get(InterviewAttempt, attempt_id)


@pytest.fixture
def completed(client, session_id):
    main_answer(client, session_id)
    score_original(session_id, quote="moved the signs")
    finish(client, session_id)
    return session_id


@pytest.fixture
def task_requests(queue, monkeypatch):
    requests = []

    def post(url, *, json, **kwargs):
        request = json["task"]["httpRequest"]
        body = json_loads(request["body"])
        # Verify a different connection can already see the saved row.
        assert attempt_row(body["attempt_id"]) is not None
        requests.append((url, request, body, kwargs))
        return SimpleNamespace(ok=True)

    monkeypatch.setattr(scoring_queue, "_get_session", lambda: SimpleNamespace(post=post))
    return requests


def json_loads(encoded):
    return json.loads(base64.b64decode(encoded))


def test_only_the_owner_can_read_save_or_score(client, completed, ai, monkeypatch):
    with monkeypatch.context() as other_student:
        other_student.setitem(app.dependency_overrides, get_current_student, lambda: str(uuid.uuid4()))
        assert client.get(f"/api/sessions/{completed}/attempts").status_code == 403
        assert submit(client, completed).status_code == 403
        assert client.post(f"{base(completed)}/score").status_code == 403

    assert list_attempts(client, completed) == []
    assert ai.calls == 0


def test_unavailable_turns_and_empty_revisions_do_not_write_or_score(client, session_id, ai):
    main_answer(client, session_id)
    assert submit(client, session_id).json()["detail"]["code"] == "session_not_completed"

    main_answer(client, session_id, "", index=1)
    finish(client, session_id)
    assert submit(client, session_id).json()["detail"]["code"] == "attempt_unavailable"
    assert submit(client, session_id, index=1).json()["detail"]["code"] == "attempt_unavailable"
    assert submit(client, session_id, index=2).json()["detail"]["code"] == "turn_not_found"
    score_original(session_id)
    assert submit(client, session_id, " \n\x00").status_code == 422
    assert submit(client, session_id, "x" * 10001).json()["detail"]["code"] == "answer_too_long"
    assert client.post(f"{base(session_id)}/score").json()["detail"]["code"] == "attempt_not_found"

    assert list_attempts(client, session_id) == []
    assert ai.calls == 0


def test_direct_score_is_idempotent_and_revisions_never_change_original_metrics(client, completed, ai):
    with SessionLocal.begin() as db:
        db.add(SessionReport(
            session_id=completed, overall=2, category_breakdown=[], strengths=[],
            growth_areas=[], recommended_next_steps=[], generated_at=datetime.now(timezone.utc),
            unscored_turns=[],
        ))
    original = get_turn(completed, 0)
    report = get_report_for_session(completed)
    history = client.get("/api/sessions/").json()
    dashboard_response = client.get("/api/sessions/stats")
    assert dashboard_response.status_code == 200
    dashboard = dashboard_response.json()
    assert history["sessions"][0]["average_rating"] == 2
    assert dashboard["questions_answered"] == 1

    first = submit(client, completed, "  " + REVISION + "\x00\n")
    assert first.status_code == 200
    saved = first.json()
    assert saved == {
        "id": saved["id"], "turn_index": 0, "answer_text": REVISION, "evaluation_status": "scored",
        "evaluation": evaluate(3).model_dump() | {
            "dimensions": [{"name": "specificity", "score": 3, "rationale": "r", "quote": None}],
            "notable_strengths": ["a"], "notable_gaps": ["b"],
        },
        "skill_changes": {},
    }
    assert submit(client, completed).json() == saved
    conflict = submit(client, completed, "I walked the new route.")
    assert (conflict.status_code, conflict.json()["detail"]["code"]) == (409, "attempt_conflict")
    assert client.post(f"{base(completed)}/score").json() == saved
    assert list_attempts(client, completed) == [saved]
    assert ai.calls == 1
    assert get_turn(completed, 0) == original
    assert get_report_for_session(completed) == report
    assert client.get("/api/sessions/").json() == history
    assert client.get("/api/sessions/stats").json() == dashboard


@pytest.mark.parametrize("error_code, attempts", [(400, 1), (429, 3)])
def test_direct_failure_returns_saved_text_and_can_be_retried(client, completed, ai, error_code, attempts):
    ai.errors.extend(APIError(error_code, {}) for _ in range(attempts))

    failed = submit(client, completed)
    assert failed.status_code == 200
    assert failed.json()["evaluation_status"] == "failed"
    assert failed.json()["answer_text"] == REVISION
    assert failed.json()["evaluation"] is None
    assert submit(client, completed).json() == failed.json()
    assert ai.calls == attempts

    retried = client.post(f"{base(completed)}/score").json()
    assert (retried["id"], retried["evaluation_status"]) == (failed.json()["id"], "scored")
    assert ai.calls == attempts + 1


@pytest.mark.parametrize("with_reply", [False, True])
def test_revision_scores_the_main_question_with_original_posting_and_grounded_quotes(
    client, session_id, ai, monkeypatch, with_reply,
):
    main_answer(client, session_id)
    if with_reply:
        ai.suggest = lambda: ("PROBE", "How many people helped?")
        assert client.post(
            f"/api/sessions/{session_id}/turns/0/follow-up",
            json={"answer_version": 1},
        ).status_code == 200
        assert client.post(
            f"/api/sessions/{session_id}/turns/0/follow-up/reply",
            json={"reply_text": "Two volunteers stayed late.", "base_version": 1},
        ).status_code == 200
    original_turn = get_turn(session_id, 0)
    score_original(session_id, follow_up=scoring._follow_up(original_turn))
    finish(client, session_id)
    with SessionLocal.begin() as db:
        row = db.get(InterviewSession, session_id)
        row.session_plan = {
            **row.session_plan, "job_posting_context": {"responsibilities": ["Coordinate event setup"]},
        }
    monkeypatch.setattr(service, "settings", replace(service.settings, attempt_score_variation=0.9))
    prompts = []

    def fake_generate(*, contents, **_):
        prompts.append(contents[0])
        # A quote from the original answer is invalid on the revision.
        quote = "moved the signs" if with_reply else "three signs"
        return SimpleNamespace(parsed=evaluate(4, quote), usage_metadata=None)

    monkeypatch.setattr(ai.models, "generate_content", fake_generate)
    saved = submit(client, session_id).json()

    (prompt,) = prompts
    assert "Question 0?" in prompt
    assert "Coordinate event setup" in prompt
    assert REVISION in prompt
    assert ORIGINAL not in prompt
    assert "Two volunteers stayed late." not in prompt
    assert "How many people helped?" not in prompt
    assert saved["evaluation"]["dimensions"][0]["quote"] == (None if with_reply else "three signs")
    assert saved["skill_changes"] == ({} if with_reply else {"specificity": 2})
    provenance = attempt_row(saved["id"]).evaluation_source
    assert provenance == {**scoring.evaluation_provenance(None), "answer_version": 1}


def test_queue_payload_and_permanent_failure_then_explicit_retry(client, completed, task_requests, ai):
    pending = submit(client, completed).json()
    assert pending["evaluation_status"] == "pending"
    assert submit(client, completed).json() == pending
    [(url, request, body, timeout)] = task_requests
    assert url.endswith("/tasks")
    assert request["url"].endswith("/tasks/score-attempt")
    assert request["oidcToken"]["serviceAccountEmail"] == scoring_queue.settings.scoring_caller_account
    assert timeout["timeout"] == timeout["max_allowed_time"] == 3.0
    assert body == {"attempt_id": pending["id"]}
    assert ai.calls == 0

    ai.errors.append(APIError(400, {}))
    assert deliver(pending["id"]).json() == {"result": "failed"}
    assert deliver(pending["id"]).json() == {"result": "skipped"}
    assert list_attempts(client, completed)[0]["evaluation_status"] == "failed"
    assert ai.calls == 1
    assert client.post(f"{base(completed)}/score").json() == pending
    assert len(task_requests) == 2
    assert deliver(pending["id"]).json() == {"result": "scored"}
    assert list_attempts(client, completed)[0]["evaluation_status"] == "scored"
    assert deliver(pending["id"]).json() == {"result": "skipped"}
    assert ai.calls == 2


def test_enqueue_and_temporary_worker_failures_are_recoverable(client, completed, task_requests, ai, monkeypatch):
    def broken_queue():
        raise OSError("Queue unavailable")

    with monkeypatch.context() as unavailable:
        unavailable.setattr(scoring_queue, "_get_session", broken_queue)
        response = submit(client, completed)
    assert response.status_code == 200
    pending = response.json()
    assert pending["evaluation_status"] == "pending"
    assert list_attempts(client, completed) == [pending]
    assert task_requests == []

    assert client.post(f"{base(completed)}/score").json() == pending
    assert len(task_requests) == 1
    ai.errors.append(APIError(429, {}))
    assert deliver(pending["id"]).status_code == 503
    assert ai.calls == 1
    assert attempt_row(pending["id"]).scoring_claimed_at is None
    assert list_attempts(client, completed) == [pending]
    assert deliver(pending["id"]).json() == {"result": "scored"}
    assert deliver(str(uuid.uuid4())).json() == {"result": "skipped"}


def test_concurrent_saves_share_one_immutable_revision(client, completed, task_requests, ai):
    with ThreadPoolExecutor(max_workers=3) as pool:
        first, repeated, different = pool.map(
            lambda text: submit(client, completed, text), [REVISION, "  " + REVISION, "A different answer."],
        )
    saved = [response.json() for response in (first, repeated, different) if response.status_code == 200]
    assert saved
    assert len({response["id"] for response in saved}) == 1
    assert all(response.status_code in (200, 409) for response in (first, repeated, different))
    assert any(response.status_code == 409 for response in (first, different))
    assert list_attempts(client, completed) == [saved[0]]
    assert len(task_requests) == 1
    assert ai.calls == 0
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(InterviewAttempt)) == 1


@pytest.mark.parametrize("mode", ["direct", "worker"])
def test_concurrent_scoring_claims_only_call_the_evaluator_once(
    client, completed, task_requests, monkeypatch, mode,
):
    pending = submit(client, completed).json()
    entered, release = Event(), Event()
    calls = []

    def blocked(*_args, **_kwargs):
        calls.append(True)
        entered.set()
        assert release.wait(timeout=8)
        return evaluate(4).model_dump()

    monkeypatch.setattr(scoring, "evaluate_standalone_answer", blocked)
    if mode == "direct":
        monkeypatch.setattr(scoring_queue, "is_on", lambda: False)

        def process():
            return client.post(f"{base(completed)}/score")
    else:
        def process():
            return deliver(pending["id"])

    with ThreadPoolExecutor(max_workers=3) as pool:
        first = pool.submit(process)
        try:
            assert entered.wait(timeout=8)
            # A committed lease is visible while the first provider call is blocked.
            assert attempt_row(pending["id"]).scoring_claimed_at is not None
            second, third = pool.submit(process), pool.submit(process)
            responses = [second.result(timeout=4), third.result(timeout=4)]
            if mode == "direct":
                assert all(response.status_code == 200 and response.json() == pending for response in responses)
            else:
                assert [response.status_code for response in responses] == [503, 503]
            assert len(calls) == 1
        finally:
            release.set()
        assert first.result(timeout=8).status_code == 200

    saved = list_attempts(client, completed)[0]
    assert saved["evaluation_status"] == "scored"
    assert saved["evaluation"]["overall"] == 4
    assert attempt_row(saved["id"]).scoring_claimed_at is None
    assert len(calls) == 1


def test_expired_claim_is_recovered_and_the_old_worker_cannot_replace_the_score(
    client, completed, task_requests, monkeypatch,
):
    pending = submit(client, completed).json()
    entered, release = Event(), Event()
    lock = Lock()
    calls = []

    def score(*_args, **_kwargs):
        with lock:
            calls.append(True)
            first = len(calls) == 1
        if first:
            entered.set()
            assert release.wait(timeout=8)
            return evaluate(2).model_dump()
        return evaluate(5).model_dump()

    monkeypatch.setattr(scoring, "evaluate_standalone_answer", score)
    with ThreadPoolExecutor(max_workers=1) as pool:
        old = pool.submit(deliver, pending["id"])
        try:
            assert entered.wait(timeout=8)
            with SessionLocal.begin() as db:
                db.get(InterviewAttempt, pending["id"]).scoring_claimed_at = (
                    datetime.now(timezone.utc) - timedelta(minutes=2)
                )
            assert deliver(pending["id"]).json() == {"result": "scored"}
        finally:
            release.set()
        assert old.result(timeout=8).json() == {"result": "skipped"}

    assert len(calls) == 2
    assert list_attempts(client, completed)[0]["evaluation"]["overall"] == 5
    assert attempt_row(pending["id"]).scoring_claimed_at is None
