"""The cap on Gemini calls in flight, against a fake provider with real threads."""

import threading
import time
from types import SimpleNamespace

import httpx
import pytest
from google.genai.errors import APIError

from app.api.sessions.scoring import is_temporary
from app.services import gemini_client
from app.services.ai_errors import AIBusyError, AITimeoutError, AIUnavailableError
from app.services.ai_limits import TASK_TIME_LIMITS
from app.services.company_research.service import Run

TASK = "parse_job_posting"
ANSWER = SimpleNamespace(parsed=None, text="ok", usage_metadata=None)


class Provider:
    """Counts the calls really in progress, whether or not anyone still waits."""

    def __init__(self, behaviour=lambda number: ANSWER):
        self.behaviour = behaviour
        self.lock = threading.Lock()
        self.running = self.most = self.calls = 0
        self.timeouts = []
        self.models = self

    def generate_content(self, *, config, **_kwargs):
        with self.lock:
            self.calls += 1
            number = self.calls
            self.running += 1
            self.most = max(self.most, self.running)
            self.timeouts.append(config.http_options.timeout / 1000)
        try:
            return self.behaviour(number)
        finally:
            with self.lock:
                self.running -= 1


@pytest.fixture
def cap(monkeypatch):
    def install(size, provider, wait=0.02):
        places = threading.BoundedSemaphore(size)
        monkeypatch.setattr(gemini_client, "_places", places)
        monkeypatch.setattr(gemini_client, "PLACE_WAIT_SECONDS", wait)
        monkeypatch.setattr(gemini_client, "FIRST_RETRY_DELAY", 0)
        monkeypatch.setattr(gemini_client, "get_genai_client", lambda: provider)
        return places

    return install


def call(**options):
    return gemini_client.call_gemini(
        contents="c", system="s", task=TASK, prompt_version="1", **options
    )


def free(places):
    """How many places are free now."""
    taken = 0
    while places.acquire(blocking=False):
        taken += 1
    for _ in range(taken):
        places.release()
    return taken


def wait_until(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.005)


def test_many_threads_with_timeouts_never_pass_the_cap(cap, monkeypatch):
    release = threading.Event()

    def behaviour(number):
        # Every other call outlives its caller's patience.
        if number % 2:
            release.wait(5)
        else:
            time.sleep(0.01)
        return ANSWER

    provider = Provider(behaviour)
    places = cap(3, provider)
    monkeypatch.setitem(TASK_TIME_LIMITS, TASK, 0.1)
    errors = []

    def run():
        try:
            call(retry_temporary=False)
        except (AIBusyError, AITimeoutError) as error:
            errors.append(type(error))

    threads = [threading.Thread(target=run) for _ in range(40)]
    try:
        for thread in threads:
            thread.start()
            time.sleep(0.002)
        for thread in threads:
            thread.join()
        assert provider.most == 3
        assert AIBusyError in errors and AITimeoutError in errors
        # Abandoned calls are still running, so they keep their places.
        assert free(places) == 3 - provider.running
        assert provider.running > 0
    finally:
        release.set()
    wait_until(lambda: free(places) == 3)


def test_an_abandoned_call_keeps_its_place_until_it_returns(cap, monkeypatch):
    release = threading.Event()
    provider = Provider(lambda number: release.wait(5) and ANSWER)
    places = cap(1, provider)
    monkeypatch.setitem(TASK_TIME_LIMITS, TASK, 0.05)
    try:
        with pytest.raises(AITimeoutError):
            call()
        with pytest.raises(AIBusyError):
            call()
        assert provider.calls == 1
    finally:
        release.set()
    wait_until(lambda: free(places) == 1)


@pytest.mark.parametrize("error", [
    APIError(429, {"error": {}}), APIError(400, {"error": {}}),
    httpx.ConnectError("down"), RuntimeError("broken"),
])
def test_a_failed_call_gives_its_place_back(cap, error):
    def behaviour(_number):
        raise error

    places = cap(1, Provider(behaviour))
    with pytest.raises((APIError, AIUnavailableError, RuntimeError)):
        call()
    assert free(places) == 1


def test_a_thread_that_fails_to_start_gives_its_place_back(cap, monkeypatch):
    places = cap(1, Provider())

    class NoThread:
        def __init__(self, **_kwargs):
            pass

        def start(self):
            raise RuntimeError("can't start new thread")

    monkeypatch.setattr(gemini_client, "threading", SimpleNamespace(Thread=NoThread))
    with pytest.raises(RuntimeError, match="new thread"):
        call()
    assert free(places) == 1


def test_a_failure_before_the_thread_gives_its_place_back(cap, monkeypatch):
    places = cap(1, Provider())

    def no_context():
        raise MemoryError

    monkeypatch.setattr(gemini_client, "copy_context", no_context)
    with pytest.raises(MemoryError):
        call()
    assert free(places) == 1


def test_no_place_is_held_between_attempts(cap, monkeypatch):
    def behaviour(number):
        if number == 1:
            raise APIError(503, {"error": {}})
        return ANSWER

    places = cap(1, Provider(behaviour))
    free_during_sleep = []
    monkeypatch.setattr(gemini_client, "time", SimpleNamespace(
        monotonic=time.monotonic, sleep=lambda _seconds: free_during_sleep.append(free(places)),
    ))
    assert call() == {"text": "ok"}
    assert free_during_sleep == [1]


def test_waiting_for_a_place_counts_toward_the_deadline(cap, monkeypatch):
    provider = Provider()
    places = cap(1, provider, wait=2)
    monkeypatch.setitem(TASK_TIME_LIMITS, TASK, 1.0)
    places.acquire()
    timer = threading.Timer(0.2, places.release)
    timer.start()
    call()
    timer.join()
    assert provider.timeouts[0] <= 0.85


def test_the_wait_for_a_place_stops_at_the_deadline(cap, monkeypatch):
    places = cap(1, Provider(), wait=10)
    monkeypatch.setitem(TASK_TIME_LIMITS, TASK, 0.05)
    places.acquire()
    start = time.monotonic()
    with pytest.raises(AIBusyError):
        call()
    assert time.monotonic() - start < 2


def test_company_research_takes_one_place_for_one_request(cap):
    """It runs call_gemini inside wait_for_provider_call, which takes no place."""
    provider = Provider()
    places = cap(1, provider)
    run = SimpleNamespace(remaining=lambda: 5.0)
    assert Run.call(run, lambda timeout_seconds: call()) == {"text": "ok"}
    assert free(places) == 1


def test_busy_is_logged_and_is_worth_trying_later(cap, caplog):
    places = cap(1, Provider())
    places.acquire()
    caplog.set_level("INFO", logger="app")
    with pytest.raises(AIBusyError) as raised:
        call()
    assert is_temporary(raised.value)
    (record,) = [r for r in caplog.records if r.message == "ai_attempt"]
    assert record.data["result"] == "busy"
    assert record.data["will_retry"] is False
    assert record.data["place_wait_ms"] >= 10
