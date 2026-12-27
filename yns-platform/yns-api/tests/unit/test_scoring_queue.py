"""The scoring settings, and what is sent to Cloud Tasks."""

import base64
import json
import logging
import os
import subprocess
import sys

import pytest
import requests
from google.auth.credentials import AnonymousCredentials
from google.auth.exceptions import DefaultCredentialsError
from google.auth.transport.requests import AuthorizedSession
from requests.adapters import BaseAdapter

from app.config import Settings
from app.log_config import JsonFormatter
from app.services import scoring_queue

MARKER = "SYNTHETIC-STUDENT-MARKER-7f3a"
QUEUE = {
    "scoring_mode": "queue",
    "scoring_queue": "projects/p/locations/l/queues/scoring",
    "scoring_worker_url": "https://worker.example.org",
    "scoring_caller_account": "caller@example.org",
}
TURN = {"session_id": "s1", "turn_index": 2, "answer_version": 3, "answer_text": MARKER}


class CloudTasks(BaseAdapter):
    """Answers in place of the network."""

    def __init__(self, status=200, error=None):
        super().__init__()
        self.status, self.error, self.sent = status, error, []

    def send(self, request, timeout=None, **_kwargs):
        self.sent.append((request, timeout))
        if self.error:
            raise self.error
        response = requests.Response()
        response.status_code = self.status
        response.request = request
        response._content = MARKER.encode()
        return response

    def close(self):
        pass


@pytest.fixture
def connect(monkeypatch):
    # A developer's .env may set a report queue.
    monkeypatch.setattr(scoring_queue, "settings", Settings(**QUEUE, report_queue=""))

    def install(**reply):
        cloud = CloudTasks(**reply)
        session = AuthorizedSession(AnonymousCredentials())
        session.mount("https://", cloud)
        monkeypatch.setattr(scoring_queue, "_session", session)
        return cloud

    return install


@pytest.fixture
def lines(caplog):
    caplog.set_level(logging.INFO, logger="app")
    caplog.handler.setFormatter(JsonFormatter())
    return lambda: [json.loads(line) for line in caplog.text.splitlines()]


def test_direct_mode_is_the_default_and_needs_nothing_else(monkeypatch):
    assert Settings.__dataclass_fields__["scoring_mode"].default == "direct"
    Settings(scoring_mode="direct", scoring_queue="", scoring_worker_url="", scoring_caller_account="")


@pytest.mark.parametrize("name", ["scoring_queue", "scoring_worker_url", "scoring_caller_account"])
def test_queue_mode_names_the_missing_setting(name):
    with pytest.raises(RuntimeError, match=rf"needs {name.upper()}\.$"):
        Settings(**{**QUEUE, name: " "})


@pytest.mark.parametrize("mode", ["", "Queue", "cloud"])
def test_an_unknown_mode_is_refused(mode):
    with pytest.raises(RuntimeError, match="SCORING_MODE"):
        Settings(**{**QUEUE, "scoring_mode": mode})


def test_a_task_names_the_answer_and_never_holds_its_text(connect, lines):
    cloud = connect()

    scoring_queue.add_task(TURN)

    ((request, timeout),) = cloud.sent
    assert request.url == f"https://cloudtasks.googleapis.com/v2/{QUEUE['scoring_queue']}/tasks"
    assert timeout is not None and timeout <= 5
    task = json.loads(request.body)["task"]
    assert "name" not in task
    assert task["httpRequest"]["httpMethod"] == "POST"
    assert task["httpRequest"]["url"] == "https://worker.example.org/tasks/score"
    assert task["httpRequest"]["oidcToken"] == {
        "serviceAccountEmail": "caller@example.org",
        "audience": "https://worker.example.org",
    }
    body = base64.b64decode(task["httpRequest"]["body"])
    assert json.loads(body) == {"session_id": "s1", "turn_index": 2, "answer_version": 3}
    assert MARKER not in request.body.decode() + body.decode()
    assert lines() == []


def test_a_report_task_names_only_the_session(connect):
    cloud = connect()

    scoring_queue.add_report_task("s1")

    ((request, _timeout),) = cloud.sent
    sent = json.loads(request.body)["task"]["httpRequest"]
    assert sent["url"] == "https://worker.example.org/tasks/write-report"
    assert json.loads(base64.b64decode(sent["body"])) == {"session_id": "s1"}


@pytest.mark.parametrize("report_queue", ["", " ", "projects/p/locations/l/queues/reports"])
def test_only_reports_use_the_report_queue_and_only_when_it_is_set(connect, monkeypatch, report_queue):
    cloud = connect()
    monkeypatch.setattr(scoring_queue, "settings", Settings(**QUEUE, report_queue=report_queue))

    scoring_queue.add_task(TURN)
    scoring_queue.add_attempt_task("a1")
    scoring_queue.add_report_task("s1")

    scoring = QUEUE["scoring_queue"]
    assert [request.url for request, _timeout in cloud.sent] == [
        f"https://cloudtasks.googleapis.com/v2/{queue}/tasks"
        for queue in (scoring, scoring, report_queue.strip() or scoring)
    ]


def test_the_report_queue_is_read_from_the_environment():
    # A new process, because settings are read when the module is imported.
    found = subprocess.run(
        [sys.executable, "-c", "from app.config import settings; print(settings.report_queue)"],
        env={**os.environ, "REPORT_QUEUE": "projects/p/locations/l/queues/reports"},
        capture_output=True, text=True, check=True,
    )
    assert found.stdout.strip() == "projects/p/locations/l/queues/reports"


@pytest.mark.parametrize(
    "reply", [{"status": 403}, {"status": 500}, {"error": requests.ConnectionError(MARKER)}]
)
def test_a_task_that_is_not_added_is_logged_without_content(connect, lines, reply):
    connect(**reply)

    scoring_queue.add_task(TURN)

    (line,) = lines()
    assert (line["event"], line["session_id"], line["turn_index"]) == ("scoring_not_queued", "s1", 2)
    assert line["status_code"] == reply.get("status")
    assert MARKER not in json.dumps(line)


def test_missing_google_credentials_do_not_stop_a_submission(connect, lines, monkeypatch):
    connect()
    monkeypatch.setattr(scoring_queue, "_session", None)

    def no_credentials(**_kwargs):
        raise DefaultCredentialsError(MARKER)

    monkeypatch.setattr(scoring_queue.google.auth, "default", no_credentials)

    scoring_queue.add_task(TURN)

    assert [line["event"] for line in lines()] == ["scoring_not_queued"]
    assert MARKER not in json.dumps(lines())
