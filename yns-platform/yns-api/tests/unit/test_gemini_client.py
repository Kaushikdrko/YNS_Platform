"""AI call limits, retries and logs, against a fake provider and a fake clock."""

import json
import logging
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
from google.auth.credentials import AnonymousCredentials
from google.auth.exceptions import DefaultCredentialsError
from google.genai import Client, types
from google.genai.errors import APIError
from pydantic import BaseModel

from app.log_config import JsonFormatter
from app.services import gemini_client
from app.services.ai_errors import AIOutputError, AITimeoutError, AIUnavailableError
from app.services.ai_limits import ATTEMPT_TIME_LIMITS, TASK_TIME_LIMITS

MARKER = "SYNTHETIC-STUDENT-MARKER-7f3a"
# A task whose attempts may use all the time it has.
UNCAPPED = "parse_job_posting"


class Answer(BaseModel):
    text: str


class Clock:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class FakeProvider:
    """Plays one scripted step per call. A step is (seconds taken, outcome)."""

    def __init__(self, clock, steps):
        self.clock = clock
        self.steps = list(steps)
        self.calls = []
        self.models = self

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        seconds, outcome = self.steps[min(len(self.calls), len(self.steps)) - 1]
        # Like the real client, give up at the timeout it was given.
        allowed = kwargs["config"].http_options.timeout / 1000
        self.clock.now += min(seconds, allowed)
        if seconds > allowed:
            raise httpx.ReadTimeout("timed out")
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def api_error(code):
    return APIError(code, {"error": {"code": code, "message": f"echo {MARKER}"}})


def response(parsed):
    usage = SimpleNamespace(
        prompt_token_count=11,
        cached_content_token_count=None,
        candidates_token_count=7,
        thoughts_token_count=3,
    )
    return SimpleNamespace(parsed=parsed, text=MARKER, usage_metadata=usage)


GOOD = response(Answer(text=MARKER))
BAD = response(None)


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(gemini_client, "time", fake)
    return fake


@pytest.fixture
def provide(monkeypatch, clock):
    def install(*outcomes, seconds=1.0):
        steps = [o if isinstance(o, tuple) else (seconds, o) for o in outcomes]
        fake = FakeProvider(clock, steps)
        monkeypatch.setattr(gemini_client, "get_genai_client", lambda: fake)
        return fake

    return install


@pytest.fixture
def lines(caplog):
    """The log lines as they are written."""
    caplog.set_level(logging.INFO, logger="app")

    def read():
        formatter = JsonFormatter()
        return [json.loads(formatter.format(record)) for record in caplog.records]

    return read


def call(task="evaluate_answer", **options):
    return gemini_client.call_gemini(
        contents=MARKER,
        system=MARKER,
        task=task,
        prompt_version="1",
        response_model=Answer,
        **options,
    )


@pytest.mark.parametrize(
    "failure, raised, attempts, result",
    [
        (api_error(429), APIError, 3, "rate_limited"),
        (api_error(500), APIError, 3, "unavailable"),
        (api_error(503), APIError, 3, "unavailable"),
        (api_error(504), APIError, 3, "unavailable"),
        (httpx.ConnectError(MARKER), AIUnavailableError, 3, "unavailable"),
        (httpx.ReadTimeout(MARKER), AIUnavailableError, 3, "unavailable"),
        (BAD, AIOutputError, 2, "schema_mismatch"),
        (api_error(400), APIError, 1, "rejected"),
        (api_error(403), APIError, 1, "rejected"),
        (api_error(404), APIError, 1, "rejected"),
        (DefaultCredentialsError(MARKER), DefaultCredentialsError, 1, "auth_error"),
        (RuntimeError(MARKER), RuntimeError, 1, "error"),
    ],
)
def test_attempts_per_error_type(provide, lines, failure, raised, attempts, result):
    provider = provide(failure)

    with pytest.raises(raised):
        call()

    assert len(provider.calls) == attempts
    assert [line["result"] for line in lines()] == [result] * attempts
    assert [line["attempt"] for line in lines()] == list(range(1, attempts + 1))


@pytest.mark.parametrize(
    "outcomes, raised, attempts",
    [
        ([api_error(429)], APIError, 1),
        ([api_error(503)], APIError, 1),
        ([httpx.ConnectError(MARKER)], AIUnavailableError, 1),
        ([(TASK_TIME_LIMITS["evaluate_answer"], GOOD)], AIUnavailableError, 1),
        ([BAD], AIOutputError, 2),
        ([BAD, api_error(429)], APIError, 2),
    ],
    ids=["rate-limit", "provider-down", "network", "stalled", "wrong-output", "wrong-then-limit"],
)
def test_a_caller_that_retries_later_gets_one_try_on_temporary_errors(
    provide, clock, lines, outcomes, raised, attempts
):
    provider = provide(*outcomes)

    with pytest.raises(raised):
        call(retry_temporary=False)

    assert len(provider.calls) == attempts
    assert sum(clock.sleeps) == 0
    assert lines()[-1]["will_retry"] is False


def test_temporary_failure_then_success_waits_with_backoff(provide, clock):
    provide(api_error(429), api_error(503), GOOD)

    assert call() == {"text": MARKER}

    first, second = clock.sleeps
    assert 0.5 <= first <= 1.5
    assert 1.0 <= second <= 3.0


def test_schema_retry_sends_a_fixed_message(provide):
    provider = provide(BAD, GOOD)

    assert call() == {"text": MARKER}
    assert provider.calls[1]["contents"] == [MARKER, gemini_client.SCHEMA_RETRY_MESSAGE]


def test_temporary_retries_do_not_grow_the_prompt(provide):
    provider = provide(api_error(503), GOOD)

    call()

    assert provider.calls[1]["contents"] == [MARKER]


def test_each_attempt_gets_only_the_time_left(provide, clock):
    provider = provide((10.0, api_error(503)), GOOD)

    call(UNCAPPED)

    first, second = [c["config"].http_options.timeout for c in provider.calls]
    assert first == TASK_TIME_LIMITS[UNCAPPED] * 1000
    assert second == int(first - (10.0 + clock.sleeps[0]) * 1000)


def test_no_retry_without_enough_time_left(provide, clock):
    limit = TASK_TIME_LIMITS[UNCAPPED]
    provider = provide((limit - 2, api_error(503)))

    with pytest.raises(APIError):
        call(UNCAPPED)

    assert len(provider.calls) == 1
    assert clock.sleeps == []


@pytest.mark.parametrize("failure", [httpx.ReadTimeout("slow"), api_error(504)])
def test_failure_that_uses_up_the_time_is_a_timeout(provide, lines, failure):
    # Just short of the limit, as a coarse timer can be.
    provider = provide((TASK_TIME_LIMITS[UNCAPPED] - 0.001, failure))

    with pytest.raises(AITimeoutError):
        call(UNCAPPED)

    assert len(provider.calls) == 1
    assert lines()[0]["result"] == "timeout"


def test_a_stalled_attempt_is_given_up_in_time_for_another(provide, lines):
    # The provider would answer, but only just inside the whole task's limit.
    provider = provide((TASK_TIME_LIMITS["evaluate_answer"] - 1, GOOD), GOOD)

    assert call() == {"text": MARKER}

    assert provider.calls[0]["config"].http_options.timeout == ATTEMPT_TIME_LIMITS["evaluate_answer"] * 1000
    assert [line["will_retry"] for line in lines()] == [True, False]


@pytest.mark.parametrize("task", sorted(ATTEMPT_TIME_LIMITS))
def test_every_capped_task_has_time_for_a_second_full_attempt(task):
    longest_wait = 1.5 * gemini_client.FIRST_RETRY_DELAY
    assert 2 * ATTEMPT_TIME_LIMITS[task] + longest_wait <= TASK_TIME_LIMITS[task]


@pytest.mark.parametrize("task", sorted(TASK_TIME_LIMITS))
def test_waits_and_attempts_stay_within_the_limit(provide, clock, task):
    provide(api_error(429), seconds=TASK_TIME_LIMITS[task] / 4)
    start = clock.now

    # The last attempt may fail either way, depending on the random waits.
    with pytest.raises((APIError, AITimeoutError)):
        call(task)

    assert clock.now - start <= TASK_TIME_LIMITS[task]


def test_hanging_call_is_abandoned_at_the_limit(monkeypatch, lines):
    release = threading.Event()
    calls = []

    class Hanging:
        models = None

        def generate_content(self, **kwargs):
            calls.append(kwargs)
            release.wait(5)
            return GOOD

    hanging = Hanging()
    hanging.models = hanging
    monkeypatch.setattr(gemini_client, "get_genai_client", lambda: hanging)
    monkeypatch.setitem(TASK_TIME_LIMITS, "evaluate_answer", 0.05)

    start = time.monotonic()
    try:
        with pytest.raises(AITimeoutError):
            call()
        # Well under the provider's 5 s, so we did not wait for it.
        assert time.monotonic() - start < 2
    finally:
        release.set()

    assert len(calls) == 1
    assert lines()[0]["result"] == "timeout"


@pytest.mark.parametrize("status", [429, 503])
def test_sdk_does_not_retry_underneath_us(monkeypatch, clock, status):
    """The real SDK client, with only the network faked."""
    requests_seen = []

    def handler(request):
        requests_seen.append(request)
        return httpx.Response(status, json={"error": {"code": status}})

    client = Client(
        vertexai=True,
        project="test-project",
        location="us-central1",
        credentials=AnonymousCredentials(),
        http_options=types.HttpOptions(
            httpx_client=httpx.Client(transport=httpx.MockTransport(handler)),
            # A client that retries by default, so only our per-call value stops it.
            retry_options=types.HttpRetryOptions(
                attempts=4, initial_delay=0.001, max_delay=0.001
            ),
        ),
    )
    monkeypatch.setattr(client._api_client, "_access_token", lambda: "test-token")
    monkeypatch.setattr(client._api_client, "_use_google_auth_sync", lambda: False)
    monkeypatch.setattr(gemini_client, "get_genai_client", lambda: client)

    with pytest.raises(APIError):
        call()

    assert len(requests_seen) == gemini_client.MAX_ATTEMPTS
    assert requests_seen[0].headers["x-server-timeout"] == "12"


def test_attempt_log_has_every_field(provide, lines):
    provide((2.5, GOOD))

    call()

    (line,) = lines()
    assert line["event"] == "ai_attempt"
    assert line["task"] == "evaluate_answer"
    assert line["prompt_version"] == "1"
    assert line["model"]
    assert line["duration_ms"] == 2500
    assert line["attempt"] == 1
    assert line["result"] == "ok"
    assert (line["input_tokens"], line["output_tokens"], line["thought_tokens"]) == (11, 7, 3)
    assert "request_id" in line


@pytest.mark.parametrize(
    "outcomes",
    [(GOOD,), (BAD,), (api_error(400),), (api_error(429),), (RuntimeError(MARKER),)],
)
def test_logs_hold_no_student_content(provide, lines, capsys, outcomes):
    provide(*outcomes)

    try:
        call()
    except Exception:
        pass

    assert lines()
    assert MARKER not in json.dumps(lines())
    captured = capsys.readouterr()
    assert MARKER not in captured.out + captured.err


def test_research_decision_caps_one_json_request(provide):
    from app.services.company_research.providers import gemini_decision

    fake = provide(response(None))
    decision = gemini_decision("{}", timeout_seconds=2)
    assert decision.text == MARKER
    assert decision.input_tokens == 11
    assert decision.output_tokens == 10

    request, = fake.calls
    config = request["config"]
    assert request["model"] == "gemini-3.5-flash-lite"
    assert config.http_options.timeout == 2000
    assert config.http_options.retry_options.attempts == 1
    assert config.max_output_tokens == 2048
    assert config.thinking_config.thinking_level == types.ThinkingLevel.LOW
    assert config.response_mime_type == "application/json"
    assert config.response_schema is None


def test_research_decision_does_not_retry_transient_provider_error(provide):
    from app.services.company_research.providers import gemini_decision

    fake = provide(api_error(503), response(None))
    with pytest.raises(APIError):
        gemini_decision("{}", timeout_seconds=8)

    assert len(fake.calls) == 1
