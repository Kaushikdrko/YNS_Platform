"""The recovery drill on staging (item 13c): break something, then watch the work come back.

Only infra/scaling/drill.sh runs this, because the worker needs other settings for each case
and everything must be turned off afterwards. It uses the students of scripts/staging_seed.py:

- ``dead-worker``: the worker exits right after it first takes each answer and each report.
- ``lost-tasks``: students finish while the queue is paused, and then the queue is emptied.
- ``database``: the database restarts while a class is being scored and others save answers.

It repairs nothing, so whatever recovers did so by itself. Progress is read from the database
once a second, with the database's own clock. scripts/staging_collect.py adds what Google saw.
drill.sh also checks that Gemini is simulated, so this doesn't.
"""

import argparse
import asyncio
import json
import os
import sys
import threading
from collections import Counter
from collections.abc import Callable, Coroutine
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, NamedTuple

import httpx
from sqlalchemy import Connection, text
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError

from scripts import load_test_api_scenario as scenario
from scripts import staging_database
from scripts.ai_baseline import percentile
from scripts.load_test_api_provider import ANSWER
from scripts.load_test_api_server import raise_open_files
from scripts.staging_load import STAGING_URL, LoadError, Recording, Supply, _new_http, sign_in
from scripts.staging_seed import API_DIR, PROJECT, SeedError, used_file

REGION = "us-central1"
QUEUE = "scoring"
SWEEP = "yns-sweep"
DATABASE = "yns-interview-postgres"

# The plan asks for 20 of each. A few more for dead workers, where we don't choose who dies.
LEAST = 20
DEAD_WORKER_FINISHES = 25
SECONDS_BETWEEN_FINISHES = 4.0
LOST_OF_EACH = 20
# Google doesn't say how long a pause takes to work. On 26 December the queue still sent every
# task about 15 s later, so wait much longer. What runs in spite of it is counted.
PAUSE_SECONDS = 120.0
# Google: emptying a queue can take up to a minute.
PURGE_SECONDS = 75.0
RESTART_FINISHES = 20
RESTART_SPREAD = 30.0
# By then the queue sends several tasks a second, so the restart interrupts some.
RESTART_AFTER = 40.0
SAVING_STUDENTS = 5
SECONDS_BETWEEN_SAVES = 2.0
# A student whose request failed tries again after this long.
SECONDS_BETWEEN_TRIES = 5.0

SECONDS_BETWEEN_POLLS = 1.0
# A query that takes longer means that the database is away, or that the tunnel hangs.
LONGEST_POLL = 15.0
# The sweep gives up after about 8 minutes. Whatever is not back after this never will be.
LONGEST_WAIT = 1200.0
LONGEST_OUTAGE = 900.0
# How long a dead worker's claim keeps the others away: SCORING_LEASE and REPORT_LEASE.
LEASES = {"answer": 60.0, "report": 120.0}
# The last poll before another worker takes over can be this much earlier.
LEASE_MARGIN = 5.0
# How long the student's page waits for a report.
PAGE_SECONDS = scenario.GIVE_UP_SECONDS

_ITEMS = text("""
    SELECT now() AS now, session_id::text AS session_id, turn_index, evaluation_status AS status,
           scoring_claimed_at AS claimed_at, scoring_requeues AS requeues, NULL AS finished_at
    FROM interview_turns WHERE session_id = ANY(CAST(:ids AS uuid[]))
    UNION ALL
    SELECT now(), session_id::text, NULL, status, claimed_at, requeues, created_at
    FROM report_jobs WHERE session_id = ANY(CAST(:ids AS uuid[]))
""")
_TURNS = text("""
    SELECT session_id::text, turn_index, answer_text, answer_version, evaluation_status
    FROM interview_turns WHERE session_id = ANY(CAST(:ids AS uuid[]))
""")
_REPORTS = text("""
    SELECT session_id::text, unscored_turns FROM session_reports
    WHERE session_id = ANY(CAST(:ids AS uuid[]))
""")
_SAVED = text("""
    SELECT session_id::text, answer_text, answer_version FROM interview_turns
    WHERE session_id = ANY(CAST(:ids AS uuid[])) AND turn_index = :turn_index
""")


async def in_thread(work: Callable[[], Any], timeout: float) -> Any:
    """``work`` in a thread that nobody waits for once ``timeout`` is over.

    A restart can leave a query hanging, and ``asyncio.to_thread`` would then hold up the end
    of the script, and with it the turn-off.
    """
    loop = asyncio.get_running_loop()
    done: asyncio.Future = loop.create_future()

    def finish(result: Any, error: BaseException | None) -> None:
        if done.done():
            return
        if error is None:
            done.set_result(result)
        else:
            done.set_exception(error)

    def run() -> None:
        result = error = None
        try:
            result = work()
        except Exception as raised:
            error = raised
        # The loop may be closed by now.
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(finish, result, error)

    threading.Thread(target=run, daemon=True).start()
    return await asyncio.wait_for(done, timeout)


class Cloud:
    """The few things the drill does to staging, as the owner. Tests use a stand-in."""

    async def _gcloud(self, *arguments: str) -> str:
        process = await asyncio.create_subprocess_exec(
            "gcloud", *arguments, f"--project={PROJECT}", "--quiet",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        output, errors = await process.communicate()
        if process.returncode:
            raise LoadError(f"gcloud {' '.join(arguments[:4])} failed: {errors.decode()[-500:].strip()}")
        return output.decode().strip()

    async def _switch(self, what: tuple[str, ...], name: str, on: bool) -> None:
        # Google refuses to pause what is paused, and to resume what runs.
        place = (name, f"--location={REGION}")
        wanted = {"RUNNING", "ENABLED"} if on else {"PAUSED"}
        if await self._gcloud(*what, "describe", *place, "--format=value(state)") not in wanted:
            await self._gcloud(*what, "resume" if on else "pause", *place)

    async def queue(self, on: bool) -> None:
        await self._switch(("tasks", "queues"), QUEUE, on)

    async def sweep(self, on: bool) -> None:
        await self._switch(("scheduler", "jobs"), SWEEP, on)

    async def count_tasks(self) -> int:
        listed = await self._gcloud(
            "tasks", "list", f"--queue={QUEUE}", f"--location={REGION}", "--format=value(name)"
        )
        return len(listed.splitlines())

    async def empty_queue(self) -> None:
        await self._gcloud("tasks", "queues", "purge", QUEUE, f"--location={REGION}")

    async def restart_database(self) -> None:
        # Not waiting inside gcloud, because it can give up before Google is done.
        operation = await self._gcloud("sql", "instances", "restart", DATABASE, "--async", "--format=value(name)")
        while await self._gcloud("sql", "operations", "describe", operation, "--format=value(status)") != "DONE":
            await asyncio.sleep(SECONDS_BETWEEN_TRIES)


class Item:
    """One answer or report, as the polls saw it."""

    def __init__(self, session_id: str, turn_index: int | None) -> None:
        self.session_id, self.turn_index = session_id, turn_index
        self.kind = "report" if turn_index is None else "answer"
        self.first_claim: datetime | None = None
        # How long it stayed held. A worker that lives saves or gives it back much sooner.
        self.held = 0.0
        self.done_at: datetime | None = None
        self.status = ""
        self.requeues = 0


class Outage(NamedTuple):
    began: datetime  # the last reply before it
    ended: datetime  # the first one after it


class Observer:
    """Polls the database, and connects again when it comes back."""

    def __init__(self, connect: Callable[[], Connection]) -> None:
        self._connect = connect
        self._connection: Connection | None = None
        self.session_ids: list[str] = []
        self.items: dict[tuple[str, int | None], Item] = {}
        self.finished_at: dict[str, datetime] = {}
        # Every answer's text and version, as read before anything was broken.
        self.before: dict[tuple[str, int], tuple[str, int]] = {}
        self.outages: list[Outage] = []
        self.last_reply: datetime | None = None
        self.away = False

    async def query(self, work: Callable[[Connection], Any]) -> Any:
        """The result, or None while the database is away."""
        known, self._connection = self._connection, None

        def run() -> tuple[Connection, Any]:
            connection = known or self._connect()
            return connection, work(connection)

        try:
            # Kept only after a good reply. A broken one isn't closed, because that could hang too.
            self._connection, result = await in_thread(run, LONGEST_POLL)
        except (OperationalError, InterfaceError, TimeoutError):
            return None
        return result

    async def clock(self) -> datetime | None:
        return await self.query(lambda connection: connection.execute(text("SELECT now()")).scalar_one())

    async def poll(self) -> bool:
        """False while the database is away."""
        ids = list(self.session_ids)
        found = await self.query(lambda connection: (
            connection.execute(text("SELECT now()")).scalar_one(),
            connection.execute(_ITEMS, {"ids": ids}).mappings().all(),
        ))
        if found is None:
            if not self.away:
                print("The database is away", flush=True)
            self.away = True
            return False
        now, rows = found
        if self.away and self.last_reply is not None:
            self.outages.append(Outage(self.last_reply, now))
            print(f"The database is back after {_seconds(self.last_reply, now):.0f} s", flush=True)
        self.away, self.last_reply = False, now
        for row in rows:
            self._note(row)
        return True

    def _note(self, row: Any) -> None:
        key = (row["session_id"], row["turn_index"])
        item = self.items.get(key)
        if item is None:
            # Scored before the drill began, so there is nothing to recover.
            if row["turn_index"] is not None and row["status"] != "pending":
                return
            item = self.items[key] = Item(*key)
        item.status, item.requeues = row["status"], row["requeues"]
        if item.first_claim is None:
            item.first_claim = row["claimed_at"]
        if item.first_claim and row["claimed_at"] == item.first_claim:
            item.held = _seconds(item.first_claim, row["now"])
        if item.done_at is None and row["status"] != "pending":
            item.done_at = row["now"]
        if row["finished_at"] is not None:
            self.finished_at[row["session_id"]] = row["finished_at"]

    def all_done(self) -> bool:
        reports = {item.session_id for item in self.items.values() if item.kind == "report"}
        return reports == set(self.session_ids) and all(item.done_at for item in self.items.values())

    async def watch(self, until: Callable[[], bool], longest: float) -> bool:
        """Poll until then. False if that took too long."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + longest
        while loop.time() < deadline:
            if await self.poll() and until():
                return True
            await asyncio.sleep(SECONDS_BETWEEN_POLLS)
        return False


class Students:
    """The students' side: finishing and saving, trying again after a failure as they would."""

    def __init__(self, client: Recording, tokens: dict[str, str]) -> None:
        self.client, self.tokens = client, tokens
        self.saves: dict[str, tuple[str, int]] = {}  # each draft's last confirmed text and version
        self.save_waits: list[float] = []  # of the saves that failed at first
        self.saves_confirmed = 0
        self.stop_saving = False

    async def _until_ok(
        self, endpoint: str, path: str, token: str, body: dict[str, Any] | None = None
    ) -> tuple[httpx.Response, int]:
        """The good reply, and how many tries failed before it."""
        failed = 0
        while True:
            sample, response = await self.client.fetch(endpoint, path, token, self.client.now(), body=body)
            if sample.status == 200:
                return response, failed
            if 400 <= sample.status < 500 and sample.status != 429:
                raise LoadError(f"A {endpoint} was refused with {sample.status}, which trying again can't fix.")
            failed += 1
            await asyncio.sleep(SECONDS_BETWEEN_TRIES)

    async def finish(self, user_id: str, session_id: str, at: float) -> None:
        await self.client.wait_until(at)
        await self._until_ok("finish", f"/api/sessions/{session_id}/finish", self.tokens[user_id])

    async def keep_saving(self, user_id: str, session_id: str) -> None:
        version = number = 0
        while not self.stop_saving:
            number += 1
            answer = f"{ANSWER}Save {number} of interview {session_id}."
            began = self.client.now()
            response, failed = await self._until_ok(
                "save", f"/api/sessions/{session_id}/turns", self.tokens[user_id],
                {"turn_index": scenario.ANSWERS_BEFORE_SAVE, "answer_text": answer, "base_version": version},
            )
            version = response.json()["answer_version"]
            if version != number:
                raise LoadError(f"Save {number} of {session_id} became version {version}.")
            self.saves[session_id] = (answer, version)
            self.saves_confirmed += 1
            if failed:
                self.save_waits.append(self.client.now() - began)
            await asyncio.sleep(SECONDS_BETWEEN_SAVES)


def _seconds(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds()


def _spread(values: list[float]) -> dict[str, Any]:
    tenths = [round(value * 10) for value in values]
    if not tenths:
        return {"count": 0}
    return {
        "count": len(tenths),
        "median": percentile(tenths, 50) / 10, "p95": percentile(tenths, 95) / 10, "max": max(tenths) / 10,
    }


class Drill(NamedTuple):
    observer: Observer
    students: Students
    cloud: Any
    supplies: dict[int, Supply]  # by the number of unscored answers in each interview to finish


async def _all(*work: Coroutine[Any, Any, Any]) -> None:
    """All of it. The first failure stops the rest."""
    try:
        async with asyncio.TaskGroup() as group:
            for one in work:
                group.create_task(one)
    except ExceptionGroup as failures:
        raise failures.exceptions[0] from None


async def _take(drill: Drill, unscored: int, count: int) -> list[list[str]]:
    observer = drill.observer
    taken = drill.supplies[unscored].to_finish(count)
    ids = {"ids": [session_id for _, session_id in taken]}
    rows = await observer.query(lambda connection: connection.execute(_TURNS, ids).all())
    if rows is None or len(rows) != count * scenario.QUESTIONS:
        raise LoadError("The interviews to finish could not be read, or are not whole. Nothing was broken.")
    observer.before.update({(row[0], row[1]): (row[2], row[3]) for row in rows})
    observer.session_ids += ids["ids"]
    return taken


async def dead_worker(drill: Drill) -> dict[str, Any]:
    await drill.cloud.queue(True)
    await drill.cloud.sweep(True)
    interviews = await _take(drill, 1, DEAD_WORKER_FINISHES)
    watching = asyncio.create_task(drill.observer.watch(drill.observer.all_done, LONGEST_WAIT))
    try:
        # One at a time: each death stops an instance, and a crowd would only wait for new ones.
        await _all(*(
            drill.students.finish(*interview, number * SECONDS_BETWEEN_FINISHES)
            for number, interview in enumerate(interviews)
        ))
        await watching
    finally:
        watching.cancel()
    recovered: dict[str, list[float]] = {kind: [] for kind in LEASES}
    for item in drill.observer.items.values():
        if item.first_claim and item.done_at:
            # Held until the lease ran out: whoever had it never saved it and never gave it back.
            if item.held >= LEASES[item.kind] - LEASE_MARGIN:
                recovered[item.kind].append(_seconds(item.first_claim, item.done_at))
    return {
        "clock": "from the moment a worker took the work and died, until another one had saved it",
        "recovery_seconds": {kind: _spread(values) for kind, values in recovered.items()},
        "invalid": [
            f"only {len(values)} {kind}s were seen to be interrupted and finished"
            for kind, values in recovered.items() if len(values) < LEAST
        ] if drill.observer.all_done() else [],
    }


async def lost_tasks(drill: Drill) -> dict[str, Any]:
    observer, cloud = drill.observer, drill.cloud
    # A sweep now would add tasks that the purge can also delete.
    await cloud.sweep(False)
    await cloud.queue(False)
    print(f"Waiting {PAUSE_SECONDS:.0f} s for the pause to work", flush=True)
    await asyncio.sleep(PAUSE_SECONDS)
    interviews = await _take(drill, 1, LOST_OF_EACH) + await _take(drill, 0, LOST_OF_EACH)
    await _all(*(
        drill.students.finish(*interview, number * 0.25) for number, interview in enumerate(interviews)
    ))
    await asyncio.sleep(5)
    queued = await cloud.count_tasks()
    print(f"{queued} tasks are in the paused queue. Emptying it", flush=True)
    await cloud.empty_queue()
    lost_at = await observer.clock()
    await asyncio.sleep(PURGE_SECONDS)
    left = await cloud.count_tasks()
    if not await observer.poll() or lost_at is None:
        raise LoadError("The database did not answer.")
    early = sum(item.first_claim is not None or item.done_at is not None for item in observer.items.values())
    await cloud.queue(True)
    await cloud.sweep(True)
    print(f"{left} tasks are left. The queue and the sweep run again", flush=True)
    await observer.watch(observer.all_done, LONGEST_WAIT)

    answered = {item.session_id for item in observer.items.values() if item.kind == "answer"}
    lost = [item for item in observer.items.values() if item.kind == "answer" or item.session_id not in answered]
    return {
        "clock": "from the moment the queue was emptied, until the work was saved",
        "recovery_seconds": {
            kind: _spread([_seconds(lost_at, i.done_at) for i in lost if i.kind == kind and i.done_at])
            for kind in LEASES
        },
        "tasks_in_the_queue_before_and_after": [queued, left],
        "invalid": [reason for wrong, reason in (
            (queued < 2 * LOST_OF_EACH, f"only {queued} tasks were in the queue to lose"),
            (left > 0, f"{left} tasks were still in the queue"),
            (early > 0, f"{early} tasks ran before the queue was emptied"),
        ) if wrong],
    }


async def database_restart(drill: Drill) -> dict[str, Any]:
    observer, students = drill.observer, drill.students
    await drill.cloud.queue(True)
    await drill.cloud.sweep(True)
    interviews = await _take(drill, 6, RESTART_FINISHES)
    supply = drill.supplies[6]
    drafts = [supply.draft() for _ in range(SAVING_STUDENTS)]

    asked: datetime | None = None

    async def restart() -> None:
        nonlocal asked
        await students.client.wait_until(RESTART_AFTER)
        asked = observer.last_reply
        print("Restarting the database", flush=True)
        await drill.cloud.restart_database()

    saving = asyncio.gather(*(students.keep_saving(draft.user_id, draft.session_id) for draft in drafts))
    restarting = asyncio.create_task(restart())
    finishing = asyncio.create_task(_all(*(
        students.finish(*interview, number * RESTART_SPREAD / RESTART_FINISHES)
        for number, interview in enumerate(interviews)
    )))
    try:
        await observer.watch(
            lambda: restarting.done() and finishing.done() and observer.all_done(), LONGEST_OUTAGE + LONGEST_WAIT
        )
        # Raise what went wrong, rather than report a drill that did not happen.
        for part in (restarting, finishing):
            if part.done():
                part.result()
        students.stop_saving = True
        await asyncio.wait_for(saving, LONGEST_POLL + scenario.CLIENT_TIMEOUT_SECONDS)
    except TimeoutError:
        raise LoadError("A save was still failing long after the database was back.") from None
    finally:
        for part in (saving, restarting, finishing):
            part.cancel()

    seconds: list[float] = []
    waiting = {"answer": 0, "report": 0}
    # An earlier one was the tunnel's. If replies stop again later, the clock has started already.
    outages = [outage for outage in observer.outages if asked and outage.ended > asked]
    if outages:
        began, ended = outages[0]
        interrupted = [
            item for item in observer.items.values()
            if item.session_id in observer.finished_at and observer.finished_at[item.session_id] <= began
            and not (item.done_at and item.done_at <= began)
        ]
        waiting = {kind: sum(item.kind == kind for item in interrupted) for kind in waiting}
        seconds = [_seconds(ended, item.done_at) for item in interrupted if item.kind == "report" and item.done_at]
    return {
        "clock": "from the database's first reply after the restart, until each waiting report was saved",
        "recovery_seconds": {"report": _spread(seconds)},
        "outage_seconds": round(_seconds(began, ended), 1) if outages else None,
        "replies_lost_times": len(outages),
        "waiting_when_it_stopped": waiting,
        "saves": {
            "confirmed": students.saves_confirmed, "failed_at_first": len(students.save_waits),
            "seconds_until_saved": _spread(students.save_waits),
        },
        "invalid": [reason for wrong, reason in (
            (not outages, "the database never stopped answering"),
            (outages and not waiting["answer"], "no answer was waiting for its score when the database stopped"),
            (outages and not students.save_waits, "no student noticed that the database stopped"),
        ) if wrong],
    }


CASES = {"dead-worker": dead_worker, "lost-tasks": lost_tasks, "database": database_restart}
NEEDS = {
    "dead-worker": {1: DEAD_WORKER_FINISHES},
    "lost-tasks": {1: LOST_OF_EACH, 0: LOST_OF_EACH},
    "database": {6: RESTART_FINISHES},
}


async def what_is_missing(drill: Drill) -> dict[str, Any]:
    """Compares the database with what the students were told. Nothing here should be above 0."""
    observer, students = drill.observer, drill.students
    ids = {"ids": observer.session_ids}
    drafts = {"ids": list(students.saves), "turn_index": scenario.ANSWERS_BEFORE_SAVE}

    def read(connection: Connection) -> tuple[dict, dict, dict]:
        return (
            {(row[0], row[1]): row[2:] for row in connection.execute(_TURNS, ids)},
            dict(connection.execute(_REPORTS, ids).tuples().all()),
            {row[0]: (row[1], row[2]) for row in connection.execute(_SAVED, drafts)},
        )

    for _ in range(3):
        if (found := await observer.query(read)) is not None:
            break
    else:
        raise LoadError("The database did not answer, so the result could not be checked.")
    turns, reports, saved = found
    gone = (None, None, None)
    return {
        "answers_gone_or_changed": sum(tuple(turns.get(key, gone)[:2]) != was for key, was in observer.before.items()),
        "answers_without_a_score": sum(turns.get(key, gone)[2] != "scored" for key in observer.before),
        "interviews_without_a_report": len(set(observer.session_ids) - set(reports)),
        "reports_that_leave_out_an_answer": sum(bool(unscored) for unscored in reports.values()),
        # The version counts every save, so an earlier one that vanished shows too. Ends are
        # trimmed as the API does.
        "confirmed_saves_not_in_the_database": sum(
            saved.get(session_id) != (answer.strip(), version)
            for session_id, (answer, version) in students.saves.items()
        ),
    }


async def perform(case: str, drill: Drill) -> dict[str, Any]:
    result = await CASES[case](drill)
    observer = drill.observer
    items = list(observer.items.values())
    missing = await what_is_missing(drill)
    reports = [item for item in items if item.kind == "report"]
    waits = [
        _seconds(observer.finished_at[item.session_id], item.done_at)
        for item in reports if item.done_at and item.session_id in observer.finished_at
    ]
    endpoints = {}
    for name in dict.fromkeys(outcome.sample.endpoint for outcome in drill.students.client.outcomes):
        mine = [outcome for outcome in drill.students.client.outcomes if outcome.sample.endpoint == name]
        endpoints[name] = {
            "requests": len(mine), "errors": dict(sorted(Counter(o.error for o in mine if o.error).items())),
        }
    return {
        "invalid_reason": "; ".join(result.pop("invalid")),
        "case": case,
        "finishes": len(observer.session_ids),
        "missing": missing,
        "recovered": not any(missing.values()),
        **result,
        "finish_to_report_seconds": _spread(waits),
        "reports_later_than_the_page_waits": len(observer.session_ids) - sum(wait <= PAGE_SECONDS for wait in waits),
        "requeued_by_the_sweep": {
            kind: dict(sorted(Counter(str(i.requeues) for i in items if i.kind == kind and i.requeues).items()))
            for kind in LEASES
        },
        "endpoints": endpoints,
    }


def to_markdown(report: dict[str, Any]) -> str:
    result = report["result"]

    def spread(values: dict[str, Any]) -> str:
        if not values["count"]:
            return "none"
        return f"{values['median']} / {values['p95']} / {values['max']} s, {values['count']} in all"

    lines = [f"# Recovery drill: {report['label']}", ""]
    if result["invalid_reason"]:
        lines += [f"**INVALID RUN: {result['invalid_reason']}.**", ""]
    lines += [f"- {name}: {value}" for name, value in report["settings"].items()]
    lines += [
        "", f"**{'Everything came back by itself.' if result['recovered'] else 'NOT everything came back.'}**", "",
        "| Missing at the end | |", "| --- | --- |",
        *(f"| {name.replace('_', ' ')} | {number} |" for name, number in result["missing"].items()),
        "", "## Recovery", "", f"Median / p95 / most, {result['clock']}.", "",
        *(f"- {kind}s: {spread(values)}" for kind, values in result["recovery_seconds"].items()),
        f"- Finish to report, all {result['finishes']} interviews: {spread(result['finish_to_report_seconds'])}",
        f"- Reports later than the {PAGE_SECONDS / 60:g} minutes that the page waits: "
        f"{result['reports_later_than_the_page_waits']}",
        "- Queued again by the sweep, as times: items: "
        + ", ".join(f"{kind}s {counts or 'none'}" for kind, counts in result["requeued_by_the_sweep"].items()),
    ]
    if "tasks_in_the_queue_before_and_after" in result:
        before, after = result["tasks_in_the_queue_before_and_after"]
        lines.append(f"- Tasks in the queue before it was emptied: {before}. After: {after}")
    if "outage_seconds" in result:
        saves = result["saves"]
        lines += [
            f"- The database did not answer for {result['outage_seconds']} s "
            f"(lost {result['replies_lost_times']} times)",
            f"- Waiting when it stopped: {result['waiting_when_it_stopped']['answer']} answers and "
            f"{result['waiting_when_it_stopped']['report']} reports",
            f"- Saves confirmed: {saves['confirmed']}. Failed at first: {saves['failed_at_first']}, "
            f"then saved after {spread(saves['seconds_until_saved'])}",
        ]
    lines += ["", "## Requests", "", "| endpoint | requests | errors |", "| --- | --- | --- |"]
    lines += [
        f"| {name} | {stats['requests']} | "
        f"{', '.join(f'{count} x {error}' for error, count in stats['errors'].items()) or 'none'} |"
        for name, stats in result["endpoints"].items()
    ]
    return "\n".join(lines) + "\n"


def read_supplies(paths: list[Path]) -> tuple[dict[int, Supply], dict[str, dict[str, str]]]:
    supplies, students = {}, {}
    for path in paths:
        if not path.exists():
            raise LoadError(f"No {path}. Run the seed first.")
        manifest = json.loads(path.read_text())
        supplies[manifest["unscored"]] = Supply(manifest, used_file(path))
        students.update({student["id"]: student for student in manifest["students"]})
    return supplies, students


async def run(options: argparse.Namespace) -> dict[str, Any]:
    supplies, students = read_supplies(options.manifest)
    for unscored, count in NEEDS[options.case].items():
        have = len(supplies[unscored].finish) if unscored in supplies else 0
        if have < count:
            raise LoadError(f"This needs {count} unused interviews with {unscored} unscored answers, and has {have}.")
    if options.case == "database" and len(supplies[6].save) < SAVING_STUDENTS:
        raise LoadError(f"This needs {SAVING_STUDENTS} unused drafts.")
    api_key, password = os.getenv("NEXT_PUBLIC_FIREBASE_API_KEY", ""), os.getenv("LOAD_TEST_PASSWORD", "")
    if not api_key or not password:
        raise LoadError("Set NEXT_PUBLIC_FIREBASE_API_KEY and LOAD_TEST_PASSWORD.")
    context = httpx.create_ssl_context()
    print(f"Signing in {len(students)} students", flush=True)
    async with httpx.AsyncClient(timeout=30, verify=context, trust_env=False) as firebase:
        tokens = await sign_in(firebase, list(students.values()), api_key, password)

    with staging_database.connect_to_staging() as connection:
        # Late work of the run before would be counted as this one's.
        if lost := await asyncio.to_thread(staging_database.wait_for_reports, connection):
            raise LoadError(f"{lost} reports of an earlier run are still waiting. Nothing was started.")
        await asyncio.to_thread(staging_database.close_app_connections, connection)
    observer = Observer(staging_database.connect_to_staging)
    async with _new_http(STAGING_URL, context) as http:
        started = datetime.now(timezone.utc)
        print(f"Started {started.isoformat(timespec='seconds')}", flush=True)
        client = Recording(http)
        result = await perform(options.case, Drill(observer, Students(client, tokens), Cloud(), supplies))
        ended = started + timedelta(seconds=client.now())
    return {
        "label": options.label,
        "settings": {
            # The names that scripts/staging_collect.py reads.
            "started (UTC)": started.isoformat(timespec="seconds"),
            "ended (UTC)": ended.isoformat(timespec="seconds"),
            "url": STAGING_URL,
            "Gemini": "simulated",
        },
        "result": result,
    }


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--label", required=True, help="names the result files")
    parser.add_argument("--manifest", type=Path, nargs="+", required=True, help="lists from the seed")
    parser.add_argument("--out", type=Path, default=API_DIR.parent / "docs" / "benchmarks" / "staging")
    options = parser.parse_args(arguments)
    outputs = [options.out / f"{options.label}.{suffix}" for suffix in ("json", "md")]
    try:
        if taken := [path for path in outputs if path.exists()]:
            raise LoadError(f"{taken[0].name} already exists. Choose another --label.")
        raise_open_files()
        report = asyncio.run(run(options))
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
