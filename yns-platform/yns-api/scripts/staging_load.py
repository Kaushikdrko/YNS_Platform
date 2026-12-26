"""Load on a deployed API for the scaling tests (item 13): sign in, send, record.

Run from yns-api/, after scripts/staging_seed.py, with the staging variables:

    .venv/bin/python -m dotenv -f ~/.yns-staging.env run -- \\
        .venv/bin/python -m scripts.staging_load \\
        --url https://yns-api-899993224058.us-central1.run.app --gemini simulated \\
        --label test3-burst-1 --finish 90 --spread 5

Send times are fixed before the run, as in the local load test. Only staging's API, or
a local one with replaced sign-in, is accepted. Real ID tokens only go to staging.

On staging with --gemini simulated, one new interview and one report are first checked to
be the fake provider's, so that a wrong setting can't cost thousands of real calls.

On staging it also waits for the last run's reports, closes the connections that the API
and the worker still hold, and counts connections every second (scripts/staging_database.py).

With --idle, it first waits without any traffic until no worker instance is left, and with
--cold no API instance either. The check comes before that wait, so a start from zero can be
checked too.
"""

import argparse
import asyncio
import base64
import json
import os
import random
import re
import sys
from collections import Counter, deque
from contextlib import AsyncExitStack, nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlsplit

import httpx
from sqlalchemy.exc import SQLAlchemyError

from scripts import load_test_api_scenario as scenario
from scripts import staging_database
from scripts.ai_baseline import percentile
from scripts.load_test_api import describe_environment
from scripts.load_test_api_provider import ANSWER
from scripts.load_test_api_server import ignore_env_file, raise_open_files
from scripts.staging_seed import API_DIR, MANIFEST, PROJECT, SeedError, used_file

STAGING_URL = "https://yns-api-899993224058.us-central1.run.app"
SIGN_IN_URL = "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"
SIGN_INS_AT_ONCE = 10
# A short outage at Firebase must not end a session of hours (it did on 26 December).
SECONDS_BETWEEN_SIGN_INS = (2, 5, 15, 30)
# Fewer than any request limit we test. All at once would start API instances before the run.
CONNECTIONS_AT_ONCE = 5
# A token lasts an hour, and the last reports are waited for after the window.
LONGEST_WINDOW = 2400
LONGEST_WARMUP = 300
# Real Gemini costs money, so only a smoke test.
MOST_REAL_FINISHES = 5
# A cold start can't be checked for the fake provider first, so it stays small too.
MOST_COLD_FINISHES = 5
# Cloud Run stops an idle instance within 15 minutes. After --idle this much longer at most.
LONGEST_EXTRA_IDLE = 600
# A run whose client sends this late says nothing about the server.
LATE_LIMIT_SECONDS = 0.1
# Saves, histories and new interviews arrive steadily; only the window's are counted.
BACKGROUND = ("save", "history", "create")
REFUSALS = (429, 503)


class LoadError(Exception):
    pass


def is_local(url: str) -> bool:
    """False for staging, True for a local API. Anything else is refused."""
    if url.rstrip("/") == STAGING_URL:
        return False
    parts = urlsplit(url)
    if (
        parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost")
        and "@" not in parts.netloc and parts.path in ("", "/")
    ):
        return True
    raise LoadError(f"--url must be {STAGING_URL} or http://127.0.0.1:PORT.")


def check_token(token: str) -> None:
    """Refuse a token for another project before it is sent anywhere."""
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        ours = (
            claims["aud"] == PROJECT
            and claims["iss"] == f"https://securetoken.google.com/{PROJECT}"
        )
    except (IndexError, KeyError, TypeError, ValueError):
        ours = False
    if not ours:
        raise LoadError(f"Sign-in returned a token that is not for {PROJECT}. Check the API key.")


async def sign_in(
    http: httpx.AsyncClient, students: list[dict[str, str]], api_key: str, password: str
) -> dict[str, str]:
    """An ID token for each student, from Firebase. Nothing here reaches the API."""
    turns = asyncio.Semaphore(SIGN_INS_AT_ONCE)

    async def one(student: dict[str, str]) -> tuple[str, str]:
        async with turns:
            for wait in (*SECONDS_BETWEEN_SIGN_INS, None):
                try:
                    response = await http.post(
                        SIGN_IN_URL,
                        # A header, so the key is in no address that an error could print.
                        headers={"x-goog-api-key": api_key},
                        json={"email": student["email"], "password": password, "returnSecureToken": True},
                    )
                except httpx.HTTPError as error:
                    if wait is None:
                        raise LoadError(f"Could not reach Firebase ({type(error).__name__}).") from None
                else:
                    if wait is None or (response.status_code != 429 and response.status_code < 500):
                        break
                await asyncio.sleep(wait)
        if response.status_code != 200:
            try:
                reason = str(response.json()["error"]["message"])
            except (KeyError, TypeError, ValueError):
                reason = "no reason given"
            raise LoadError(f"Sign-in failed for {student['email']}: {response.status_code} {reason}")
        token = response.json()["idToken"]
        check_token(token)
        return student["id"], token

    return dict(await asyncio.gather(*(one(student) for student in students)))


async def confirm_simulated(http: httpx.AsyncClient, token: str, interview: scenario.Interview) -> None:
    """Raise unless a new interview's plan and a finished one's report are the fake's.

    The plan shows what the API calls, and in queue mode the report what the worker calls.
    Each is recognised by fixed text of the fake provider, which no model would repeat.
    These requests are not part of the results.
    """
    # ``app`` must not read .env, which names other settings.
    ignore_env_file()
    from app.services import fake_gemini

    def refuse(what: str) -> LoadError:
        return LoadError(
            f"Stopped before any load: {what} could not be confirmed as simulated. "
            "Check FAKE_GEMINI and GEMINI_MODEL on the API and the worker."
        )

    client = scenario.Client(http)
    sample, response = await client.fetch(
        "check", "/api/sessions/", token, client.now(),
        body={"session_type": "behavioral", "use_job_posting": False},
    )
    try:
        questions = response.json()["session_plan"]["questions"]
        fake = [questions[0]["text"], questions[-1]["text"]] == [
            fake_gemini._OPENING[2], fake_gemini._CLOSING[2]
        ]
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        fake = False
    if not fake:
        raise refuse(f"the new interview (status {sample.status})")

    finished = await client.send(
        "check", f"/api/sessions/{interview.session_id}/finish", interview.user_id, client.now()
    )
    fake = False
    if finished.status == 200 and await scenario.poll_for_report(client, interview) is not None:
        _, response = await client.fetch(
            "check", f"/api/reports/{interview.session_id}", interview.user_id, client.now(),
            method="GET",
        )
        steps = {detail.next_step for detail in fake_gemini._DETAILS.values()} | {fake_gemini._LAST_STEP}
        try:
            fake = bool(steps.intersection(response.json()["report"]["recommended_next_steps"]))
        except (AttributeError, KeyError, TypeError, ValueError):
            pass
    if not fake:
        raise refuse("the report")


def schedule(options: argparse.Namespace) -> list[scenario.Event]:
    """Every send time: the local load test's, plus steady finishes and new interviews."""
    events = scenario.schedule(
        options.finish, seed=options.seed, warmup=options.warmup, window=options.duration,
        save_rate=options.save_rate, history_rate=options.history_rate, spread=options.spread,
    )
    events += [
        scenario.Event(options.warmup + index / options.finish_rate, "finish", options.finish + index)
        for index in range(int(options.duration * options.finish_rate))
    ]
    if options.create_rate:
        events += [
            scenario.Event(index / options.create_rate, "create", index)
            for index in range(int((options.warmup + options.duration) * options.create_rate))
        ]
    return sorted(events)


class Outcome(NamedTuple):
    sample: scenario.Sample
    error: str  # blank if the reply was a right one


def _error(sample: scenario.Sample, response: httpx.Response | None) -> str:
    if response is None:
        return sample.failure or "no reply"
    # 202: the worker is going to write the report. 404: it is not written yet.
    if sample.status in (200, 202) or (sample.endpoint, sample.status) == ("report check", 404):
        return ""
    try:
        body = response.json()
        detail = body.get("detail")
        code = body.get("code") or (detail.get("code") if isinstance(detail, dict) else None)
    except (ValueError, AttributeError):
        code = None  # Cloud Run's own refusals are not JSON.
    return f"{sample.status} {code}" if code else str(sample.status)


class Recording(scenario.Client):
    """The load test's client, which also keeps why each request failed."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.outcomes: list[Outcome] = []

    async def fetch(self, *args: Any, **kwargs: Any) -> tuple[scenario.Sample, httpx.Response | None]:
        sample, response = await super().fetch(*args, **kwargs)
        self.outcomes.append(Outcome(sample, _error(sample, response)))
        return sample, response

    def fail_locally(self, endpoint: str, at: float) -> None:
        sample = scenario.Sample(endpoint, at, 0.0, 0.0, 0, scenario.LOCAL_FAILURE)
        self.samples.append(sample)
        self.outcomes.append(Outcome(sample, "no unused interview left"))


class Draft(NamedTuple):
    user_id: str
    session_id: str
    version: int


class Supply:
    """The seeded interviews no run has used. Each is noted before it is sent."""

    def __init__(self, manifest: dict[str, Any], used: Path) -> None:
        self.used = used
        seen = set(used.read_text().split()) if used.exists() else set()
        self.finish = deque(pair for pair in manifest["finish"] if pair[1] not in seen)
        self.save = deque(pair for pair in manifest["save"] if pair[1] not in seen)
        self.idle: deque[Draft] = deque()

    def _note(self, session_ids: list[str]) -> None:
        with self.used.open("a") as file:
            file.writelines(f"{session_id}\n" for session_id in session_ids)

    def to_finish(self, count: int) -> list[list[str]]:
        taken = [self.finish.popleft() for _ in range(count)]
        self._note([session_id for _, session_id in taken])
        return taken

    def draft(self) -> Draft | None:
        """A draft with no save in flight, or a new one."""
        if self.idle:
            return self.idle.popleft()
        if not self.save:
            return None
        user_id, session_id = self.save.popleft()
        self._note([session_id])
        return Draft(user_id, session_id, 0)


async def run_events(
    client: Recording, events: list[scenario.Event], supply: Supply,
    tokens: dict[str, str], browsers: list[str], practicing: list[str],
) -> list[tuple[float, float | None, float]]:
    """Send everything.

    Returns, for each finish, when it was due, when its report was read, and when the
    wait for it ended.
    """
    finishes = [event for event in events if event.kind == "finish"]
    interviews = {
        event.index: scenario.Interview(tokens[user_id], session_id)
        for event, (user_id, session_id) in zip(finishes, supply.to_finish(len(finishes)), strict=True)
    }
    reports: list[tuple[float, float | None, float]] = []

    async def finish(event: scenario.Event) -> None:
        interview = interviews[event.index]
        finished = await client.send(
            "finish", f"/api/sessions/{interview.session_id}/finish", interview.user_id, event.at
        )
        ready = None
        if finished.status == 200:
            ready = await scenario.poll_for_report(client, interview)
        reports.append((event.at, ready, client.now() if ready is None else ready))

    async def save(event: scenario.Event) -> None:
        await client.wait_until(event.at)
        draft = supply.draft()
        if draft is None:
            client.fail_locally("save", event.at)
            return
        sample, response = await client.fetch(
            "save", f"/api/sessions/{draft.session_id}/turns", tokens[draft.user_id], event.at,
            # A new text each time, or the API takes it for a retry and writes nothing.
            body={
                "turn_index": scenario.ANSWERS_BEFORE_SAVE,
                "answer_text": f"{ANSWER}Save {event.index}.",
                "base_version": draft.version,
            },
        )
        if sample.status == 200:
            supply.idle.append(draft._replace(version=response.json()["answer_version"]))
        elif sample.status in REFUSALS:
            supply.idle.append(draft)
        # Otherwise it may or may not have been saved, so the draft is left alone.

    async def one(event: scenario.Event) -> None:
        if event.kind == "finish":
            await finish(event)
        elif event.kind == "save":
            await save(event)
        elif event.kind == "history":
            token = tokens[browsers[event.index % len(browsers)]]
            await client.send("history", "/api/sessions/", token, event.at, method="GET")
        else:
            token = tokens[practicing[event.index % len(practicing)]]
            await client.send(
                "create", "/api/sessions/", token, event.at,
                body={"session_type": "behavioral", "use_job_posting": False},
            )

    async with asyncio.TaskGroup() as group:
        for event in events:
            group.create_task(one(event))
    return reports


def _ms(seconds: float) -> int:
    return round(seconds * 1000)


def _percentiles(seconds: list[float]) -> dict[str, int] | None:
    if not seconds:
        return None
    values = [_ms(value) for value in seconds]
    return {
        "p50": percentile(values, 50), "p95": percentile(values, 95),
        "p99": percentile(values, 99), "max": max(values),
    }


def summarize(
    outcomes: list[Outcome], reports: list[tuple[float, float | None, float]], *,
    warmup: float, duration: float, burst: bool,
) -> dict[str, Any]:
    counted = [
        outcome for outcome in outcomes
        if outcome.sample.endpoint not in BACKGROUND
        or warmup <= outcome.sample.scheduled < warmup + duration
    ]
    endpoints = {}
    for name in dict.fromkeys(outcome.sample.endpoint for outcome in counted):
        mine = [outcome for outcome in counted if outcome.sample.endpoint == name]
        errors = Counter(outcome.error for outcome in mine if outcome.error)
        endpoints[name] = {
            "requests": len(mine),
            "ok_ms": _percentiles([o.sample.latency for o in mine if not o.error]),
            "errors": dict(sorted(errors.items())),
            "refused_ms": _percentiles(
                [o.sample.latency for o in mine if o.sample.status in REFUSALS]
            ),
        }

    ready = [(due, at) for due, at, _ in reports if at is not None]
    if burst:
        # To the last outcome, so that a report that failed slowly or never came counts.
        counted_reports = len(ready)
        seconds = (
            max(ended for _, _, ended in reports) - min(due for due, _, _ in reports)
            if reports else 0.0
        )
        clock = "from the first finish to the last outcome, failures included"
    else:
        counted_reports = sum(warmup <= at < warmup + duration for _, at in ready)
        seconds = duration
        clock = "reports read within the measured window, over its length"

    # From `woke`, not `late`: over the internet, connecting takes real time.
    woke = [outcome.sample.woke for outcome in outcomes]
    late_p99 = percentile(woke, 99) if woke else 0.0
    local = sum(outcome.sample.failure == scenario.LOCAL_FAILURE for outcome in outcomes)
    invalid = []
    if late_p99 > LATE_LIMIT_SECONDS:
        invalid.append(f"the client sent late (p99 {_ms(late_p99)} ms)")
    if local:
        invalid.append(f"{local} requests failed on the client's side")

    minutes: dict[int, dict[str, Any]] = {}

    def minute(at: float) -> dict[str, Any]:
        return minutes.setdefault(int(at // 60), {"finishes": 0, "reports": 0, "saves": [], "errors": 0})

    for due, at, _ in reports:
        minute(due)["finishes"] += 1
        if at is not None:
            minute(at)["reports"] += 1
    for sample, error in outcomes:
        if error:
            minute(sample.scheduled)["errors"] += 1
        elif sample.endpoint == "save":
            minute(sample.scheduled)["saves"].append(_ms(sample.latency))

    first = min(outcomes, key=lambda outcome: outcome.sample.scheduled, default=None)
    return {
        "invalid_reason": "; ".join(invalid),
        "finishes": len(reports),
        "reports_ready": len(ready),
        "reports_per_minute": round(counted_reports * 60 / seconds, 1) if seconds > 0 else 0.0,
        "throughput_clock": clock,
        "finish_to_report_ms": _percentiles([at - due for due, at in ready]),
        "first_request": first and {
            "endpoint": first.sample.endpoint, "ms": _ms(first.sample.latency),
            "error": first.error,
        },
        "endpoints": endpoints,
        "minutes": [
            {
                "minute": number, "finishes": row["finishes"], "reports": row["reports"],
                "save_p95_ms": percentile(row["saves"], 95) if row["saves"] else None,
                "errors": row["errors"],
            }
            for number, row in sorted(minutes.items())
        ],
        "latest_send_ms": _ms(max((outcome.sample.late for outcome in outcomes), default=0.0)),
    }


# scripts/staging_collect.py reads all but the cost.
CONSOLE = (
    "Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.",
    "Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and "
    "queue/task_attempt_delays.",
    "Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.",
    "Cost: the billing report for the day.",
)


def to_markdown(report: dict[str, Any]) -> str:
    result = report["result"]

    def spread(values: dict[str, int] | None) -> str:
        return "-" if values is None else " / ".join(str(values[k]) for k in ("p50", "p95", "p99", "max"))

    def table(header: list[str], rows: list[list[Any]]) -> list[str]:
        lines = [header, ["---"] * len(header), *rows]
        return ["| " + " | ".join(str(cell) for cell in line) + " |" for line in lines]

    lines = [f"# Staging load: {report['label']}", ""]
    if result["invalid_reason"]:
        lines += [f"**INVALID RUN: {result['invalid_reason']}.**", ""]
    lines += [f"- {name}: {value}" for name, value in report["settings"].items()]
    first = result["first_request"]
    lines += [
        "",
        f"Finishes: {result['finishes']}. Reports ready: {result['reports_ready']} "
        f"({result['reports_per_minute']} a minute: {result['throughput_clock']}).",
        f"Finish to report ms (p50 / p95 / p99 / max): {spread(result['finish_to_report_ms'])}",
    ]
    if first:
        lines.append(
            f"First request: {first['endpoint']}, {first['ms']} ms{', ' + first['error'] if first['error'] else ''}"
        )
    lines += [
        "", "## Requests", "",
        "Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.", "",
    ]
    lines += table(
        ["endpoint", "requests", "successful, ms", "errors", "refused with 429 or 503, ms"],
        [
            [
                name, stats["requests"], spread(stats["ok_ms"]),
                ", ".join(f"{count} x {error}" for error, count in stats["errors"].items()) or "none",
                spread(stats["refused_ms"]),
            ]
            for name, stats in result["endpoints"].items()
        ],
    )
    lines += ["", "## By minute", "", "Minute 0 starts at the start time above.", ""]
    lines += table(
        ["minute", "finishes due", "reports ready", "save p95 ms", "errors"],
        [
            [row["minute"], row["finishes"], row["reports"], row["save_p95_ms"] or "-", row["errors"]]
            for row in result["minutes"]
        ],
    )
    if database := report.get("database"):
        most = database["most_connections"]
        lines += [
            "", "## Database", "",
            f"Most connections, each at its own moment: {most['api']} API, {most['worker']} worker, {most['everyone']} in all. "
            f"Most reports waiting: {database['most_reports_waiting']}. "
            f"Lost by an earlier run: {database['reports_lost_before']}.",
        ]
        if database["failure"]:
            lines.append(f"**The counting stopped early ({database['failure']}).**")
    lines += [
        "", f"The latest any request had been sent: {result['latest_send_ms']} ms after its time.",
        "", "## Not measured by the client", "",
        "Read by scripts/staging_collect.py, or in Google's console between the start and end times above:", "",
    ]
    lines += [f"- {note}" for note in CONSOLE]
    lines += ["", "The client's own network is part of every time."]
    return "\n".join(lines) + "\n"


def _new_http(url: str, context: Any) -> httpx.AsyncClient:
    """``scenario.http_client`` does not check certificates, and real tokens need that."""
    return httpx.AsyncClient(
        base_url=url,
        timeout=scenario.CLIENT_TIMEOUT_SECONDS,
        limits=httpx.Limits(
            max_connections=None, max_keepalive_connections=None,
            keepalive_expiry=scenario.KEEPALIVE_SECONDS,
        ),
        trust_env=False,
        verify=context,
    )


async def open_connections(clients: list[httpx.AsyncClient]) -> None:
    """Connect every client before the run. No route answers this, so it takes no thread."""
    turns = asyncio.Semaphore(CONNECTIONS_AT_ONCE)

    async def one(client: httpx.AsyncClient) -> None:
        async with turns:
            await client.get("/load-test-open-connection")

    await asyncio.gather(*(one(client) for client in clients), return_exceptions=True)


async def run(options: argparse.Namespace, manifest: dict[str, Any]) -> dict[str, Any]:
    local = is_local(options.url)
    supply = Supply(manifest, used_file(options.manifest))
    events = schedule(options)
    needed = sum(event.kind == "finish" for event in events)
    check = not local and options.gemini == "simulated" and (not options.cold or options.idle > 0)
    if local:
        checked = "not checked: a local API"
    elif options.gemini == "real":
        checked = "not needed: real Gemini was stated"
    elif not check:
        checked = "NOT checked: a cold start, which the check would warm"
    else:
        checked = "passed: a new interview's plan and a report were the fake provider's"
    # Each save in flight holds a draft, so allow for a few seconds of slow replies.
    drafts = min(len(manifest["students"]), int(options.save_rate * 5) + 1) if options.save_rate else 0
    if needed + check > len(supply.finish) or drafts > len(supply.save):
        raise LoadError(
            f"This needs {needed + check} unused interviews to finish and {drafts} drafts; "
            f"{len(supply.finish)} and {len(supply.save)} are left. Run the seed again, "
            "with a larger --finish or --save if that is not enough."
        )
    browsers = manifest["browsers"]
    ids = [student["id"] for student in manifest["students"]]
    practicing = [user_id for user_id in ids if user_id not in browsers]
    print(
        f"{needed} finishes, {options.save_rate:g} saves, {options.history_rate:g} histories and "
        f"{options.create_rate:g} new interviews a second, {options.warmup:g} s warm-up and "
        f"{options.duration:g} s window.",
        flush=True,
    )
    context = httpx.create_ssl_context()
    if local:
        tokens = {user_id: user_id for user_id in ids}
    else:
        api_key = os.getenv("NEXT_PUBLIC_FIREBASE_API_KEY", "")
        password = os.getenv("LOAD_TEST_PASSWORD", "")
        if not api_key or not password:
            raise LoadError("Set NEXT_PUBLIC_FIREBASE_API_KEY and LOAD_TEST_PASSWORD.")
        print(f"Signing in {len(ids)} students", flush=True)
        async with httpx.AsyncClient(timeout=30, verify=context, trust_env=False) as firebase:
            tokens = await sign_in(firebase, manifest["students"], api_key, password)

    async with AsyncExitStack() as cleanup:
        database = None if local else cleanup.enter_context(staging_database.connect_to_staging())
        lost_before = 0
        if database is not None:
            lost_before = await asyncio.to_thread(staging_database.wait_for_reports, database)
        http = await cleanup.enter_async_context(_new_http(options.url, context))
        if check:
            print("Checking that Gemini is simulated", flush=True)
            [(user_id, session_id)] = supply.to_finish(1)
            await confirm_simulated(
                http, tokens[random.choice(practicing)],
                scenario.Interview(tokens[user_id], session_id),
            )
        clients = {
            token: await cleanup.enter_async_context(_new_http(options.url, context))
            for token in tokens.values()
        }
        idled = None
        if database is not None and options.idle:
            print(f"Waiting at least {options.idle:g} s without traffic, until the instances are gone", flush=True)
            idled = await staging_database.wait_until_idle(
                database, options.idle, options.idle + LONGEST_EXTRA_IDLE, api_too=options.cold
            )
        if not options.cold:
            await open_connections(list(clients.values()))
        if database is not None and not options.cold:
            await asyncio.to_thread(staging_database.close_app_connections, database)
        started = datetime.now(timezone.utc)
        print(f"Started {started.isoformat(timespec='seconds')}", flush=True)
        client = Recording(http, clients)
        watcher = staging_database.Watcher(database) if database is not None else None
        with watcher or nullcontext():
            reports = await run_events(client, events, supply, tokens, browsers, practicing)
        ended = started + timedelta(seconds=client.now())

    settings = {
        "started (UTC)": started.isoformat(timespec="seconds"),
        "ended (UTC)": ended.isoformat(timespec="seconds"),
        "url": options.url,
        "sign-in": "replaced (local)" if local else "Firebase ID tokens",
        "Gemini, as stated when run": options.gemini or "not stated",
        "fake Gemini check": checked,
        "burst of finishes / spread, s": f"{options.finish} / {options.spread:g}",
        "finishes a second": options.finish_rate,
        "warm-up / window, s": f"{options.warmup:g} / {options.duration:g}",
        "saves / histories / new interviews a second":
            f"{options.save_rate:g} / {options.history_rate:g} / {options.create_rate:g}",
        "unscored answers in each finished interview": manifest["unscored"],
        "cold start": "yes" if options.cold else "no",
        "waited without traffic": "no" if idled is None else (
            f"{idled.seconds:.0f} s, connections still open: {idled.api} API, {idled.worker} worker"
        ),
        "seed": options.seed,
        **{f"client {name}": value for name, value in describe_environment().items() if name != "date"},
    }
    result = summarize(
        client.outcomes, reports, warmup=options.warmup, duration=options.duration,
        burst=not options.finish_rate,
    )
    if idled is not None and not idled.gone:
        result["invalid_reason"] = "; ".join(filter(None, [
            result["invalid_reason"], "it did not start from zero: an instance was still connected to the database",
        ]))
    if options.all_reports and result["reports_ready"] < result["finishes"]:
        result["invalid_reason"] = "; ".join(filter(None, [
            result["invalid_reason"], f"only {result['reports_ready']} of {result['finishes']} reports were read",
        ]))
    report = {"label": options.label, "settings": settings, "result": result}
    if watcher is not None:
        report["database"] = {"reports_lost_before": lost_before, **watcher.summary()}
    return report


def parse_options(arguments: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True, help=f"{STAGING_URL} or a local API")
    parser.add_argument("--label", required=True, help="names the result files")
    parser.add_argument("--gemini", choices=("simulated", "real"), help="what the service is set to")
    parser.add_argument("--finish", type=int, default=0, help="students finishing together")
    parser.add_argument("--spread", type=float, default=10.0, help="seconds the burst takes")
    parser.add_argument("--finish-rate", type=float, default=0.0, help="steady finishes a second")
    parser.add_argument("--warmup", type=float, default=10.0, help="seconds before the finishes")
    parser.add_argument("--duration", type=float, default=60.0, help="seconds measured after that")
    parser.add_argument("--save-rate", type=float, default=5.0, help="answers saved a second")
    parser.add_argument("--history-rate", type=float, default=2.0, help="histories opened a second")
    parser.add_argument("--create-rate", type=float, default=0.0, help="new interviews a second")
    parser.add_argument("--cold", action="store_true", help="send nothing before the first request")
    parser.add_argument(
        "--idle", type=float, default=0.0,
        help="seconds without traffic before the run, so that it starts with no worker (with --cold, no API either)",
    )
    parser.add_argument(
        "--all-reports", action="store_true",
        help="the run only counts if every report was read, for tests that compare how long it takes",
    )
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--out", type=Path, help="folder for the result files")
    options = parser.parse_args(arguments)
    try:
        local = is_local(options.url)
    except LoadError as error:
        parser.error(str(error))
    if options.cold:
        options.warmup = 0.0
    numbers = (
        options.finish, options.spread, options.finish_rate, options.warmup, options.duration,
        options.save_rate, options.history_rate, options.create_rate, options.idle,
    )
    if not all(number >= 0 for number in numbers):
        parser.error("counts, rates and times can't be negative")
    if not (0 < options.duration <= LONGEST_WINDOW and options.warmup <= LONGEST_WARMUP
            and options.spread <= LONGEST_WARMUP):
        parser.error(
            f"--duration is up to {LONGEST_WINDOW}; --warmup and --spread up to {LONGEST_WARMUP}"
        )
    if options.idle and local:
        parser.error("--idle is only for staging")
    if options.idle and options.idle + LONGEST_EXTRA_IDLE + options.warmup + options.duration > LONGEST_WINDOW:
        parser.error(f"--idle, {LONGEST_EXTRA_IDLE} s more, --warmup and --duration are up to {LONGEST_WINDOW} together")
    if not local and options.gemini is None:
        parser.error("say what the service is set to: --gemini simulated or --gemini real")
    if options.gemini == "real" and (
        options.finish > MOST_REAL_FINISHES or options.finish_rate or options.create_rate
    ):
        parser.error(f"with real Gemini: --finish up to {MOST_REAL_FINISHES}, no --finish-rate or --create-rate")
    if options.cold and (
        options.finish > MOST_COLD_FINISHES or options.finish_rate or options.create_rate
    ):
        parser.error(f"with --cold: --finish up to {MOST_COLD_FINISHES}, no --finish-rate or --create-rate")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", options.label):
        parser.error("--label may hold letters, digits, dots, dashes and underscores")
    if options.out is None:
        options.out = API_DIR / ".local-logs" if local else API_DIR.parent / "docs" / "benchmarks"
    return options


def main(arguments: list[str] | None = None) -> None:
    options = parse_options(arguments)
    outputs = [options.out / f"{options.label}.{suffix}" for suffix in ("json", "md")]
    try:
        if taken := [path for path in outputs if path.exists()]:
            raise LoadError(f"{taken[0].name} already exists. Choose another --label.")
        if not options.manifest.exists():
            raise LoadError(f"No {options.manifest}. Run the seed first.")
        manifest = json.loads(options.manifest.read_text())
        raise_open_files()
        options.out.mkdir(parents=True, exist_ok=True)
        report = asyncio.run(run(options, manifest))
    except (LoadError, SeedError) as error:
        sys.exit(str(error))
    except SQLAlchemyError as error:
        sys.exit(f"Could not read the database ({type(error).__name__}). Is the tunnel in Terminal B running?")
    markdown = to_markdown(report)
    outputs[1].write_text(markdown)
    # Last and in one step: infra/scaling/common.sh takes this file as proof of a whole run.
    partial = outputs[0].with_suffix(".partial")
    partial.write_text(json.dumps(report, indent=1) + "\n")
    partial.replace(outputs[0])
    print(f"\n{markdown}\nSaved {outputs[0]} and {outputs[1].name}")


if __name__ == "__main__":
    main()
