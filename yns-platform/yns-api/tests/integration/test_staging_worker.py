"""The worker as staging runs it for the scaling tests, in a process of its own.

It has staging's project ID and nothing else of staging's: the database is the local
test one, Gemini is simulated and there are no credentials.
"""

import contextlib
import socket
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session

from app.models import InterviewTurn, ReportJob, SessionReport
from scripts import load_test_api_scenario as scenario
from scripts.load_test_api_server import child_environment

pytestmark = pytest.mark.database
API_DIR = Path(__file__).resolve().parents[2]
# app.config must not add a developer's .env to the environment given here.
CODE = (
    "import sys, dotenv; dotenv.load_dotenv = lambda *a, **k: False; "
    "import uvicorn; uvicorn.run(sys.argv[1], port=int(sys.argv[2]), log_level='error')"
)


def staging_environment(engine, scratch, **changes):
    return {
        **child_environment(engine.url.render_as_string(hide_password=False), scratch_dir=str(scratch)),
        "GCP_PROJECT_ID": "yns-interview-staging",
        "FAKE_GEMINI": "true",
        "GEMINI_MODEL": "simulated",
        **changes,
    }


@contextlib.contextmanager
def running_worker(environment):
    with socket.socket() as found:
        found.bind(("127.0.0.1", 0))
        port = found.getsockname()[1]
    process = subprocess.Popen(
        [sys.executable, "-c", CODE, "app.worker:app", str(port)],
        cwd=API_DIR, env=environment, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    )
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60, trust_env=False) as http:
            for _ in range(300):
                with contextlib.suppress(httpx.TransportError):
                    if http.get("/health").status_code == 200:
                        break
                assert process.poll() is None, process.stderr.read()
                time.sleep(0.1)
            yield process, http
    finally:
        process.kill()
        process.communicate()


def expect_exit(environment, path, body):
    with running_worker(environment) as (process, http):
        with pytest.raises(httpx.TransportError):
            http.post(path, json=body)
        assert process.wait(timeout=10) == 1
        log = process.stderr.read() + process.stdout.read()
        exits = [line for line in log.splitlines() if "worker_exit_after_claim" in line]
        assert len(exits) == 1 and body["session_id"] in exits[0]


def test_a_worker_that_exits_after_each_first_claim_still_finishes_the_work(database, tmp_path):
    interview = scenario.seed_students(database, finishers=1, savers=0).finishers[0]
    index = scenario.QUESTIONS - 1
    with Session(database) as db:
        db.add(ReportJob(session_id=interview.session_id, status="pending"))
        db.commit()
    environment = staging_environment(database, tmp_path, WORKER_EXIT_AFTER_CLAIM="true")
    answer = {"session_id": interview.session_id, "turn_index": index, "answer_version": 1}
    report = {"session_id": interview.session_id}

    def turn(db):
        return db.query(InterviewTurn).filter_by(session_id=interview.session_id, turn_index=index).one()

    expect_exit(environment, "/tasks/score", answer)
    with running_worker(environment) as (_process, http):
        # The dead worker's lease still protects the answer.
        assert http.post("/tasks/score", json=answer).status_code == 503
    with Session(database) as db:
        saved = turn(db)
        assert saved.evaluation_status == "pending" and saved.scoring_claimed_at is not None
        # As if its lease had run out.
        saved.scoring_claimed_at -= timedelta(minutes=5)
        db.commit()
    with running_worker(environment) as (_process, http):
        assert http.post("/tasks/score", json=answer).json() == {"result": "scored"}

    expect_exit(environment, "/tasks/write-report", report)
    with running_worker(environment) as (_process, http):
        assert http.post("/tasks/write-report", json=report).status_code == 503
    with Session(database) as db:
        assert turn(db).evaluation_source["model"] == "simulated"
        job = db.get(ReportJob, interview.session_id)
        assert job.status == "pending" and job.claimed_at is not None
        job.claimed_at -= timedelta(minutes=5)
        db.commit()
    with running_worker(environment) as (_process, http):
        assert http.post("/tasks/write-report", json=report).json() == {"result": "written"}
    with Session(database) as db:
        assert db.get(SessionReport, interview.session_id) is not None


@pytest.mark.parametrize("module", ["app.main", "app.worker"])
@pytest.mark.parametrize("change, reason", [
    ({"GCP_PROJECT_ID": "yns-interview-platform"}, "FAKE_GEMINI"),
    ({"GEMINI_MODEL": "gemini-3.5-flash-lite"}, "GEMINI_MODEL"),
    ({"FAKE_GEMINI": "false", "WORKER_EXIT_AFTER_CLAIM": "true",
      "GCP_PROJECT_ID": "yns-interview-platform"}, "WORKER_EXIT_AFTER_CLAIM"),
])
def test_the_api_and_the_worker_refuse_to_start(tmp_path, module, change, reason):
    environment = {
        **child_environment("postgresql+psycopg2://a:b@127.0.0.1:1/c", scratch_dir=str(tmp_path)),
        "GCP_PROJECT_ID": "yns-interview-staging", "FAKE_GEMINI": "true",
        "GEMINI_MODEL": "simulated", **change,
    }
    code = f"import dotenv; dotenv.load_dotenv = lambda *a, **k: False; import {module}"
    refused = subprocess.run(
        [sys.executable, "-c", code], cwd=API_DIR, env=environment, capture_output=True, text=True
    )
    assert refused.returncode != 0 and reason in refused.stderr
