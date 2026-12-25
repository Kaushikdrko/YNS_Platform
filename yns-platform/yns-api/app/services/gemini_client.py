"""The one way to call Gemini: time limits, typed retries and a log per attempt.

google-genai 2.8.0 retries nothing unless ``retry_options`` asks for it, and we
ask for one attempt so its retries never multiply with ours. Its ``timeout``
limits each network read or write, not the whole call, so each attempt also
runs in a thread that we stop waiting for when the task's time is up.

Each process makes at most ``settings.gemini_max_concurrent`` calls at once. A
call holds its place until the provider call really ends, which for a call we
stopped waiting for is later than the caller's error.
"""

import logging
import queue
import random
import threading
import time
from contextvars import ContextVar, copy_context
from typing import Any, Callable

import httpx
import requests
from google import genai
from google.auth.exceptions import GoogleAuthError, TransportError
from google.genai import types
from google.genai.errors import APIError
from pydantic import BaseModel

from app import tracing
from app.config import settings
from app.demo_mode import allows_fake_ai
from app.services.ai_errors import AIBusyError, AIOutputError, AITimeoutError, AIUnavailableError
from app.services.ai_limits import ATTEMPT_TIME_LIMITS, TASK_TIME_LIMITS

logger = logging.getLogger(__name__)

# Attempts in total, including the first.
MAX_ATTEMPTS = 3
FIRST_RETRY_DELAY = 1.0
# A retry with less time than this left is very unlikely to finish.
MIN_ATTEMPT_SECONDS = 3.0
# How long a call waits for one of the process's places before it is refused.
PLACE_WAIT_SECONDS = 1.0
# Timers are coarse: a network timeout can fire just short of the deadline.
TIMER_TOLERANCE = 0.05
TEMPORARY_STATUS_CODES = {408, 429, 500, 502, 503, 504}
NETWORK_ERRORS = (
    httpx.TransportError,
    requests.ConnectionError,
    requests.Timeout,
    TransportError,
)
SCHEMA_RETRY_MESSAGE = (
    "Your previous response did not match the required JSON schema. "
    "Return only JSON that matches it."
)

_client: genai.Client | None = None
_places = threading.BoundedSemaphore(settings.gemini_max_concurrent)
# How long the current attempt waited for its place, for its log line.
_place_wait_ms: ContextVar[int | None] = ContextVar("place_wait_ms", default=None)


def get_genai_client() -> genai.Client:
    global _client
    if _client is None and allows_fake_ai(settings.demo_mode):
        from app.services.fake_gemini import FakeGemini

        _client = FakeGemini()
    if _client is None:
        _client = genai.Client(
            vertexai=True,
            project=settings.gcp_project_id,
            location=settings.gcp_location,
        )
    return _client


def call_gemini(
    contents: list[types.Part | str] | str,
    system: str,
    *,
    task: str,
    prompt_version: str,
    model: str = settings.gemini_model,
    response_model: type[BaseModel] | None = None,
    retry_temporary: bool = True,
    timeout_seconds: float | None = None,
    max_output_tokens: int | None = None,
    thinking_config: types.ThinkingConfig | None = None,
    json_output: bool = False,
    include_usage: bool = False,
) -> Any:
    """Run one AI task within its time limit.

    Pass ``retry_temporary=False`` if the caller tries again later by itself. A
    rate limit, outage or timeout then ends the call, and only output that does
    not fit the schema gets its one retry.

    A caller can shorten the task deadline with `timeout_seconds`.
    `include_usage` returns the result and the SDK's usage metadata as a pair.

    Raises AIBusyError (no free place), AITimeoutError, AIOutputError or
    AIUnavailableError, or the provider's APIError or GoogleAuthError.
    """
    config_kwargs: dict[str, Any] = {"system_instruction": system}
    if max_output_tokens is not None:
        config_kwargs["max_output_tokens"] = max_output_tokens
    if thinking_config is not None:
        config_kwargs["thinking_config"] = thinking_config
    if response_model is not None or json_output:
        config_kwargs["response_mime_type"] = "application/json"
    if response_model is not None:
        config_kwargs["response_schema"] = response_model

    contents_list: list[Any] = contents if isinstance(contents, list) else [contents]
    time_limit = TASK_TIME_LIMITS[task]
    if timeout_seconds is not None:
        time_limit = min(time_limit, timeout_seconds)
    deadline = time.monotonic() + time_limit
    schema_retried = False
    call_start = time.monotonic()

    for attempt in range(1, MAX_ATTEMPTS + 1):
        with tracing.gemini_attempt() as span:
            start = time.monotonic()
            response = None
            error: Exception | None = None
            _place_wait_ms.set(None)
            try:
                seconds = min(deadline - start, ATTEMPT_TIME_LIMITS.get(task, float("inf")))
                response = _generate(model, contents_list, config_kwargs, seconds)
                result = _read_result(response, response_model)
            except Exception as exc:
                error = exc

            now = time.monotonic()
            outcome = "ok" if error is None else _classify(error)
            # A failure that used up the time is a timeout, whatever it looked like.
            if error is not None and outcome in ("rate_limited", "unavailable") and now >= deadline - TIMER_TOLERANCE:
                outcome = "timeout"

            delay = None
            if attempt < MAX_ATTEMPTS:
                if retry_temporary and outcome in ("rate_limited", "unavailable", "timeout"):
                    delay = FIRST_RETRY_DELAY * 2 ** (attempt - 1) * random.uniform(0.5, 1.5)
                elif outcome == "schema_mismatch" and not schema_retried:
                    delay = 0.0
            if delay is not None and deadline - now - delay < MIN_ATTEMPT_SECONDS:
                delay = None

            _log_attempt(
                span,
                task=task,
                prompt_version=prompt_version,
                model=model,
                attempt=attempt,
                duration_ms=int((now - start) * 1000),
                # Since the call began, so the last line of a call includes retries and waits.
                elapsed_ms=int((now - call_start) * 1000),
                result=outcome,
                will_retry=delay is not None,
                error=error,
                response=response,
                place_wait_ms=_place_wait_ms.get(),
            )

        if error is None:
            if include_usage:
                return result, getattr(response, "usage_metadata", None)
            return result
        if delay is None:
            break
        if outcome == "schema_mismatch":
            schema_retried = True
            contents_list = contents_list + [SCHEMA_RETRY_MESSAGE]
        else:
            time.sleep(delay)

    if outcome == "timeout":
        raise AITimeoutError() from None
    if isinstance(error, NETWORK_ERRORS):
        raise AIUnavailableError() from error
    raise error


def _generate(model: str, contents: list[Any], config_kwargs: dict, seconds: float) -> Any:
    """One request to the provider, once a place is free.

    ``seconds`` covers both the wait for a place and the request.
    """
    if seconds <= 0:
        raise AITimeoutError()
    # The semaphore this place came from, so that it goes back to the same one.
    places = _places
    start = time.monotonic()
    taken = places.acquire(timeout=min(PLACE_WAIT_SECONDS, seconds))
    waited = time.monotonic() - start
    _place_wait_ms.set(int(waited * 1000))
    if not taken:
        raise AIBusyError()

    handed_over = False
    try:
        seconds -= waited
        if seconds <= 0:
            raise AITimeoutError()
        config = types.GenerateContentConfig(
            **config_kwargs,
            http_options=types.HttpOptions(
                # Milliseconds. Zero would mean no timeout.
                timeout=max(1, int(seconds * 1000)),
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        handed_over = True
        return wait_for_provider_call(
            lambda: get_genai_client().models.generate_content(
                model=model, contents=contents, config=config
            ),
            seconds,
            on_end=places.release,
        )
    finally:
        if not handed_over:
            places.release()


def wait_for_provider_call(
    call: Callable[[], Any], seconds: float, *, on_end: Callable[[], None] | None = None
) -> Any:
    """Return ``call()``, or raise AITimeoutError after ``seconds``.

    A thread cannot be stopped, so an abandoned request runs on until the SDK's
    own timeout ends it. The provider may still charge for it.

    ``on_end`` runs exactly once, when ``call`` itself has ended, however late
    that is, or at once if its thread could not be started.
    """
    def run() -> None:
        try:
            outcome = (context.run(call), None)
        except BaseException as exc:
            outcome = (None, exc)
        # Before the caller hears, so that its next call finds the place free.
        if on_end is not None:
            on_end()
        finished.put(outcome)

    try:
        finished: queue.Queue = queue.Queue(maxsize=1)
        context = copy_context()
        threading.Thread(target=run, daemon=True).start()
    except BaseException:
        if on_end is not None:
            on_end()
        raise
    try:
        result, error = finished.get(timeout=seconds)
    except queue.Empty:
        raise AITimeoutError() from None
    if error is not None:
        raise error
    return result


def _read_result(response: Any, response_model: type[BaseModel] | None) -> dict:
    if response_model is None:
        return {"text": response.text}
    # The SDK leaves ``parsed`` empty when the text does not fit the schema.
    if response.parsed is None:
        raise AIOutputError()
    return response.parsed.model_dump()


def _classify(error: Exception) -> str:
    if isinstance(error, AIBusyError):
        return "busy"
    if isinstance(error, AITimeoutError):
        return "timeout"
    if isinstance(error, AIOutputError):
        return "schema_mismatch"
    if isinstance(error, APIError):
        if error.code == 429:
            return "rate_limited"
        return "unavailable" if error.code in TEMPORARY_STATUS_CODES else "rejected"
    # TransportError is also a GoogleAuthError, so network errors come first.
    if isinstance(error, NETWORK_ERRORS):
        return "unavailable"
    if isinstance(error, GoogleAuthError):
        return "auth_error"
    return "error"


def _log_attempt(span: Any, *, error: Exception | None, response: Any, **fields: Any) -> None:
    """Metadata only. Never the prompt, the output or an error message."""
    usage = getattr(response, "usage_metadata", None)
    fields.update(
        input_tokens=getattr(usage, "prompt_token_count", None),
        cached_tokens=getattr(usage, "cached_content_token_count", None),
        output_tokens=getattr(usage, "candidates_token_count", None),
        thought_tokens=getattr(usage, "thoughts_token_count", None),
        error_type=type(error).__name__ if error is not None else None,
        status_code=error.code if isinstance(error, APIError) else None,
    )
    tracing.describe_attempt(span, fields)
    level = logging.INFO if error is None else logging.WARNING
    logger.log(level, "ai_attempt", extra={"data": fields})
