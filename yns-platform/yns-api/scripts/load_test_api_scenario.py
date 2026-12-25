"""A class finishing together: the data, the fixed schedule and the client.

Send times are fixed before the run starts, and no request waits for another
student's reply. Latency counts from the scheduled time, so a server that falls
behind cannot hide it.
"""

import asyncio
import random
import uuid
from datetime import datetime, timezone
from typing import Any, NamedTuple

import httpx
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from scripts.load_test_api_provider import ANSWER, QUOTE

# A plan's usual length.
QUESTIONS = 6
# Answers a saving student already has, so a save locks a few turns as it would.
ANSWERS_BEFORE_SAVE = 2
# Students who only open their history, and the interviews each has finished.
BROWSERS = 10
PAST_INTERVIEWS = 5
# How long the browser waits for a report.
CLIENT_TIMEOUT_SECONDS = 180.0

QUESTION = {
    "id": "q1",
    "category": "values",
    "difficulty": "core",
    "text": "What problem do you want to solve?",
    "intent": "Purpose",
    "rubric_focus": ["specificity", "alignment_to_passion"],
}
EVALUATION = {
    "dimensions": [
        {"name": name, "score": 3, "rationale": "Names a place.", "quote": QUOTE}
        for name in QUESTION["rubric_focus"]
    ],
    "overall": 3,
    "notable_strengths": ["Names a real need."],
    "notable_gaps": ["Add a result."],
}


class Interview(NamedTuple):
    user_id: str
    session_id: str


class Students(NamedTuple):
    finishers: list[Interview]
    savers: list[Interview]
    browsers: list[str]


class Event(NamedTuple):
    at: float  # seconds from the start of the run
    kind: str  # "save", "history" or "finish"
    index: int


class Sample(NamedTuple):
    endpoint: str
    scheduled: float  # seconds from the start of the run
    latency: float  # from the scheduled time to the whole reply
    late: float  # how long after the scheduled time the whole request had been sent
    status: int  # 0 if there was no reply
    # Why there was none: "local send failure", "timeout" or "no reply".
    failure: str = ""


# The client's own side failing, so the server was never properly asked.
_LOCAL_FAILURES = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.WriteError,
    httpx.WriteTimeout,
    httpx.PoolTimeout,
    httpx.LocalProtocolError,
)
LOCAL_FAILURE = "local send failure"


def _describe_failure(error: httpx.HTTPError) -> str:
    if isinstance(error, _LOCAL_FAILURES):
        return LOCAL_FAILURE
    return "timeout" if isinstance(error, httpx.TimeoutException) else "no reply"


def schedule(
    level: int,
    *,
    seed: int,
    warmup: float,
    window: float,
    save_rate: float,
    history_rate: float,
    spread: float,
) -> list[Event]:
    """Every send time, fixed in advance.

    Saves and history openings arrive evenly from the start. After ``warmup``,
    ``level`` students finish at random moments within ``spread`` seconds.
    """
    events = [
        Event(index / rate, kind, index)
        for kind, rate in (("save", save_rate), ("history", history_rate))
        if rate > 0
        for index in range(int((warmup + window) * rate))
    ]
    rng = random.Random(seed)
    finishes = sorted(warmup + rng.uniform(0, spread) for _ in range(level))
    events += [Event(at, "finish", index) for index, at in enumerate(finishes)]
    return sorted(events)


def seed_students(engine: Engine, *, finishers: int, savers: int) -> Students:
    """New synthetic students for one run.

    A finisher has answered every question and every answer but the last is scored.
    """
    from app.models import AppUser, CareerProfile, InterviewSession, InterviewTurn

    now = datetime.now(timezone.utc)
    dates = {"created_at": now, "updated_at": now}
    users: list[Any] = []
    careers: list[Any] = []
    sessions: list[Any] = []
    turns: list[Any] = []

    def student() -> str:
        user_id = str(uuid.uuid4())
        users.append(AppUser(
            id=user_id, email=f"{user_id}@example.org", user_type="college_student", **dates
        ))
        careers.append(CareerProfile(user_id=user_id, target_job_title="Engineer", **dates))
        return user_id

    def interview(user_id: str, status: str, answered: int, scored: int) -> Interview:
        session_id = str(uuid.uuid4())
        questions = [{**QUESTION, "id": f"q{number}"} for number in range(1, QUESTIONS + 1)]
        sessions.append(InterviewSession(
            id=session_id, user_id=user_id, session_type="behavioral", status=status,
            session_plan={"session_type": "behavioral", "questions": questions},
            started_at=now, created_at=now,
            completed_at=now if status == "completed" else None,
        ))
        turns.extend(
            InterviewTurn(
                session_id=session_id, turn_index=index, question=questions[index],
                answer_text=ANSWER, answer_version=1, created_at=now,
                evaluation=EVALUATION if index < scored else None,
                evaluation_status="scored" if index < scored else "pending",
            )
            for index in range(answered)
        )
        return Interview(user_id, session_id)

    finishing = [
        interview(student(), "in_progress", QUESTIONS, QUESTIONS - 1) for _ in range(finishers)
    ]
    saving = [
        interview(student(), "in_progress", ANSWERS_BEFORE_SAVE, ANSWERS_BEFORE_SAVE)
        for _ in range(savers)
    ]
    browsing = [student() for _ in range(BROWSERS)]
    for user_id in browsing:
        for _ in range(PAST_INTERVIEWS):
            interview(user_id, "completed", QUESTIONS, QUESTIONS)

    with Session(engine) as db:
        for rows in (users, careers, sessions, turns):
            db.add_all(rows)
            db.flush()
        db.commit()
    return Students(finishing, saving, browsing)


class Client:
    """Sends requests at their scheduled times and records each one."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http
        self.samples: list[Sample] = []
        self.start = asyncio.get_running_loop().time()

    def now(self) -> float:
        """Seconds since the run started."""
        return asyncio.get_running_loop().time() - self.start

    async def wait_until(self, at: float) -> None:
        await asyncio.sleep(max(0.0, at - self.now()))

    async def send(
        self, endpoint: str, path: str, user_id: str, at: float,
        *, method: str = "POST", body: dict[str, Any] | None = None,
    ) -> Sample:
        await self.wait_until(at)
        # Replaced once the transport says the request has gone, which is after
        # any wait for a connection. A transport in memory says nothing.
        late = self.now() - at

        async def trace(event: str, _info: dict[str, Any]) -> None:
            nonlocal late
            if event.endswith(".send_request_body.complete"):
                late = self.now() - at

        failure = ""
        try:
            response = await self.http.request(
                method, path, json=body, headers={"Authorization": f"Bearer {user_id}"},
                extensions={"trace": trace},
            )
            status = response.status_code
        except httpx.HTTPError as error:
            status, failure = 0, _describe_failure(error)
        sample = Sample(endpoint, at, self.now() - at, late, status, failure)
        self.samples.append(sample)
        return sample


async def request_report(client: Client, interview: Interview) -> Sample:
    """Ask for the report and wait until it is ready.

    Today the one request does both. When the worker writes reports, the waiting
    goes here.
    """
    return await client.send(
        "report", f"/api/reports/{interview.session_id}", interview.user_id, client.now()
    )


async def run_schedule(client: Client, events: list[Event], students: Students) -> list[float]:
    """Send everything. Returns each finish-to-report time."""
    finish_to_report: list[float] = []

    async def finish(event: Event) -> None:
        interview = students.finishers[event.index]
        finished = await client.send(
            "finish", f"/api/sessions/{interview.session_id}/finish", interview.user_id, event.at
        )
        if finished.status != 200:
            return
        report = await request_report(client, interview)
        if report.status == 200:
            finish_to_report.append(report.scheduled + report.latency - event.at)

    async def one(event: Event) -> None:
        if event.kind == "finish":
            await finish(event)
        elif event.kind == "save":
            interview = students.savers[event.index]
            await client.send(
                "save", f"/api/sessions/{interview.session_id}/turns", interview.user_id,
                event.at,
                body={"turn_index": ANSWERS_BEFORE_SAVE, "answer_text": ANSWER, "base_version": 0},
            )
        else:
            user_id = students.browsers[event.index % len(students.browsers)]
            await client.send("history", "/api/sessions/", user_id, event.at, method="GET")

    async with asyncio.TaskGroup() as group:
        for event in events:
            group.create_task(one(event))
    return finish_to_report


def http_client(base_url: str) -> httpx.AsyncClient:
    """With no limit on connections, so a slow server can't hold back a send."""
    return httpx.AsyncClient(
        base_url=base_url,
        timeout=CLIENT_TIMEOUT_SECONDS,
        limits=httpx.Limits(max_connections=None, max_keepalive_connections=None),
        # A proxy from the environment has no business with a local server.
        trust_env=False,
    )
