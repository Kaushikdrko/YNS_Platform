"""The recovery drill against a local API, worker and Postgres, with stand-ins for Google.

The queue is scripts/load_test_api_tasks.py, which can also be paused and emptied here. The
database "restarts" by closing every connection and refusing new ones for a while.
"""

import asyncio
import threading
from contextlib import contextmanager, suppress
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from scripts import load_test_api_queue, staging_database, staging_drill, staging_seed
from scripts.load_test_api_tasks import TaskQueue
from scripts.staging_load import LoadError, Recording
from tests.integration import local_db

pytestmark = pytest.mark.database


class StandInQueue(TaskQueue):
    """A queue that can be paused and emptied, and a sweep that can be switched off."""

    def __init__(self, *arguments, **options):
        super().__init__(*arguments, **options)
        self.held, self.paused, self.sweeping = [], False, True

    def add(self, task):
        if self.paused:
            self.held.append(task)
        else:
            super().add(task)

    async def _sweep(self):
        if self.sweeping:
            await super()._sweep()


class StandInCloud:
    def __init__(self, queue, url, *, outage=3.0, purge_works=True):
        self.stand_in, self.url, self.outage, self.purge_works = queue, url, outage, purge_works
        self.done = []

    async def queue(self, on):
        self.done.append(f"queue {on}")
        self.stand_in.paused = not on
        if on:
            held, self.stand_in.held = self.stand_in.held, []
            for task in held:
                self.stand_in.add(task)

    async def sweep(self, on):
        self.done.append(f"sweep {on}")
        self.stand_in.sweeping = on

    async def count_tasks(self):
        return len(self.stand_in.held)

    async def empty_queue(self):
        self.done.append("empty")
        if self.purge_works:
            self.stand_in.held.clear()

    async def restart_database(self):
        admin = create_engine(local_db.database_url(), isolation_level="AUTOCOMMIT")
        name = self.url.database
        with admin.connect() as connection:
            connection.execute(text(f"ALTER DATABASE {name} ALLOW_CONNECTIONS false"))
            connection.execute(text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :name"
            ), {"name": name})
            await asyncio.sleep(self.outage)
            connection.execute(text(f"ALTER DATABASE {name} ALLOW_CONNECTIONS true"))
        admin.dispose()


def seed(engine, folder, interviews):
    """Interviews as the seed makes them, and its lists. ``interviews`` counts them by unscored answers."""
    who = [staging_seed.student(number) for number in range(12)]
    paths = []
    for index, (unscored, count) in enumerate(interviews.items()):
        options = staging_seed.Options(students=12, finish=count, save=1, unscored=unscored)
        with Session(engine) as db:
            have = staging_seed.usable_interviews(db, who, unscored)
            missing = staging_seed.missing_interviews(who, have, options)
            staging_seed.add_rows(db, missing, [] if index else who, unscored)
            db.commit()
            path = folder / f"seed-{unscored}.json"
            staging_seed.write_manifest(path, who, staging_seed.usable_interviews(db, who, unscored), unscored)
        paths.append(path)
    return staging_drill.read_supplies(paths)


@contextmanager
def local_stack(monkeypatch, url):
    monkeypatch.setattr(load_test_api_queue, "TaskQueue", StandInQueue)
    stack = load_test_api_queue.Stack(url)
    try:
        yield stack
    finally:
        stack.close()


def perform(case, stack, url, supplies, students, cloud):
    async def go():
        base = f"http://127.0.0.1:{stack.read()['port']}"
        async with httpx.AsyncClient(base_url=base, timeout=60, trust_env=False) as http:
            sides = staging_drill.Students(Recording(http), {student: student for student in students})
            observer = staging_drill.Observer(lambda: staging_database.connect(url))
            return await staging_drill.perform(case, staging_drill.Drill(observer, sides, cloud, supplies))

    return asyncio.run(go())


@pytest.fixture
def quick(monkeypatch):
    for name, value in {
        "LEAST": 3, "LOST_OF_EACH": 3, "PAUSE_SECONDS": 0.0, "PURGE_SECONDS": 1.0, "RESTART_FINISHES": 4, "RESTART_SPREAD": 2.0,
        "RESTART_AFTER": 3.0, "SAVING_STUDENTS": 2, "SECONDS_BETWEEN_SAVES": 0.3,
        "SECONDS_BETWEEN_TRIES": 0.5, "SECONDS_BETWEEN_POLLS": 0.2,
    }.items():
        monkeypatch.setattr(staging_drill, name, value)


@contextmanager
def sweeping_early(stack, engine):
    """Sweeps every second, as if the work had been queued 3 minutes earlier than it was."""
    stop = threading.Event()

    def run():
        while not stop.wait(1):
            if stack.queue.paused or not stack.queue.sweeping:
                continue
            # Nothing to do while the database is away.
            with suppress(OperationalError, httpx.HTTPError):
                with engine.begin() as db:
                    # Once for each item. The sweep gives up after 3 tries, which are minutes apart in real use.
                    for table, column, tries in (
                        ("interview_turns", "scoring_queued_at", "scoring_requeues"),
                        ("report_jobs", "queued_at", "requeues"), ("report_jobs", "updated_at", "requeues"),
                    ):
                        db.execute(text(
                            f"UPDATE {table} SET {column} = {column} - interval '3 minutes' "
                            f"WHERE {tries} = 0 AND {column} > now() - interval '2 minutes'"
                        ))
                    # A claim that was never given back runs out in seconds instead of minutes.
                    for table, column in (("interview_turns", "scoring_claimed_at"), ("report_jobs", "claimed_at")):
                        db.execute(text(
                            f"UPDATE {table} SET {column} = {column} - interval '3 minutes' "
                            f"WHERE {column} < now() - interval '6 seconds'"
                        ))
                httpx.post(f"{stack.queue.worker_url}/tasks/sweep", timeout=30, trust_env=False)

    thread = threading.Thread(target=run)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


def test_lost_tasks_come_back_through_the_sweep(database, empty_database, monkeypatch, tmp_path, quick):
    supplies, students = seed(database, tmp_path, {1: 1, 0: 1})
    with local_stack(monkeypatch, empty_database) as stack, sweeping_early(stack, database):
        cloud = StandInCloud(stack.queue, empty_database)
        result = perform("lost-tasks", stack, empty_database, supplies, students, cloud)
    assert cloud.done == ["sweep False", "queue False", "empty", "queue True", "sweep True"]
    assert result["recovered"] and not result["invalid_reason"], result
    assert result["tasks_in_the_queue_before_and_after"] == [6, 0]
    assert result["recovery_seconds"]["answer"]["count"] == result["recovery_seconds"]["report"]["count"] == 3
    assert sum(result["requeued_by_the_sweep"]["answer"].values()) == 3
    assert "Everything came back by itself" in staging_drill.to_markdown(
        {"label": "x", "settings": {}, "result": result}
    )


def test_a_queue_that_kept_its_tasks_does_not_count(database, empty_database, monkeypatch, tmp_path, quick):
    supplies, students = seed(database, tmp_path, {1: 1, 0: 1})
    with local_stack(monkeypatch, empty_database) as stack:
        cloud = StandInCloud(stack.queue, empty_database, purge_works=False)
        result = perform("lost-tasks", stack, empty_database, supplies, students, cloud)
    assert "6 tasks were still in the queue" in result["invalid_reason"]


def test_a_class_survives_a_database_restart(database, empty_database, monkeypatch, tmp_path, quick):
    supplies, students = seed(database, tmp_path, {6: 1})
    with local_stack(monkeypatch, empty_database) as stack, sweeping_early(stack, database):
        cloud = StandInCloud(stack.queue, empty_database)
        result = perform("database", stack, empty_database, supplies, students, cloud)
    assert result["recovered"] and not result["invalid_reason"], result
    assert 2.5 < result["outage_seconds"] < 10
    assert result["waiting_when_it_stopped"]["report"] == result["recovery_seconds"]["report"]["count"] > 0
    assert result["waiting_when_it_stopped"]["answer"] > 0
    assert result["saves"]["confirmed"] > result["saves"]["failed_at_first"] > 0
    assert result["endpoints"]["save"]["errors"]


def test_a_restart_that_nobody_noticed_does_not_count(database, empty_database, monkeypatch, tmp_path, quick):
    supplies, students = seed(database, tmp_path, {6: 1})

    class Nothing(StandInCloud):
        async def restart_database(self):
            pass

    with local_stack(monkeypatch, empty_database) as stack:
        result = perform("database", stack, empty_database, supplies, students, Nothing(stack.queue, empty_database))
    assert "the database never stopped answering" in result["invalid_reason"]


def test_missing_work_is_found(database, empty_database, tmp_path):
    supplies, _students = seed(database, tmp_path, {1: 1})
    [(user_id, session_id)] = supplies[1].to_finish(1)
    draft = supplies[1].draft()
    supplies[1].finish.appendleft([user_id, session_id])

    async def look():
        observer = staging_drill.Observer(lambda: staging_database.connect(empty_database))
        assert await staging_drill._take(staging_drill.Drill(observer, None, None, supplies), 1, 1) == [[user_id, session_id]]
        # Before the first poll, so only what was read at the start can show that it is gone.
        with database.begin() as db:
            db.execute(text("DELETE FROM interview_turns WHERE session_id = :id AND turn_index = 0"), {"id": session_id})
        await observer.poll()
        assert not observer.all_done()
        sides = staging_drill.Students(Recording(None), {})
        sides.saves[draft.session_id] = ("Told that this was saved.", 1)
        return await staging_drill.what_is_missing(staging_drill.Drill(observer, sides, None, supplies))

    assert asyncio.run(look()) == {
        "answers_gone_or_changed": 1, "answers_without_a_score": 2, "interviews_without_a_report": 1,
        "reports_that_leave_out_an_answer": 0, "confirmed_saves_not_in_the_database": 1,
    }


def test_only_a_wait_as_long_as_the_lease_counts_as_an_interruption(monkeypatch):
    """Three answers and reports: two of each kept until the lease ran out, one given back early."""
    monkeypatch.setattr(staging_drill, "LEAST", 2)
    began = datetime(2026, 12, 27, tzinfo=timezone.utc)

    class Watched(staging_drill.Observer):
        async def watch(self, _until, _longest):
            for number, (answer, report) in enumerate(((70, 150), (75, 160), (90, 200))):
                for turn, seconds in ((5, answer), (None, report)):
                    item = self.items[(str(number), turn)] = staging_drill.Item(str(number), turn)
                    item.first_claim, item.done_at = began, began + timedelta(seconds=seconds)
                    item.held = 2.0 if number == 2 else staging_drill.LEASES[item.kind] - 1
            self.session_ids = ["0", "1", "2"]
            return True

    class Sides:
        async def finish(self, *_arguments):
            pass

    async def take(_drill, _unscored, count):
        return [["user", str(number)] for number in range(count)]

    monkeypatch.setattr(staging_drill, "_take", take)
    cloud = StandInCloud(type("Queue", (), {"held": []})(), None)
    drill = staging_drill.Drill(Watched(None), Sides(), cloud, {})
    result = asyncio.run(staging_drill.dead_worker(drill))
    assert cloud.done == ["queue True", "sweep True"] and result["invalid"] == []
    assert result["recovery_seconds"] == {
        "answer": {"count": 2, "median": 70.0, "p95": 75.0, "max": 75.0},
        "report": {"count": 2, "median": 150.0, "p95": 160.0, "max": 160.0},
    }
    monkeypatch.setattr(staging_drill, "LEAST", 3)
    drill = staging_drill.Drill(Watched(None), Sides(), cloud, {})
    assert len(asyncio.run(staging_drill.dead_worker(drill))["invalid"]) == 2


def test_a_query_that_hangs_counts_as_away_and_is_left_behind(monkeypatch):
    monkeypatch.setattr(staging_drill, "LONGEST_POLL", 0.1)
    release = threading.Event()

    async def look():
        observer = staging_drill.Observer(release.wait)
        assert await observer.poll() is False and observer.away
        release.set()
        await asyncio.sleep(0.05)
        assert observer._connection is None  # the late one is not used

    asyncio.run(look())


def test_google_is_only_asked_for_what_is_not_so_yet(monkeypatch):
    asked = []
    states = {"tasks": "RUNNING", "scheduler": "PAUSED"}

    class Recorded(staging_drill.Cloud):
        async def _gcloud(self, *arguments):
            asked.append(arguments[2])
            return states[arguments[0]]

    async def switch():
        cloud = Recorded()
        await cloud.queue(True)
        await cloud.sweep(False)
        assert asked == ["describe", "describe"]
        await cloud.queue(False)
        await cloud.sweep(True)
        assert asked[2:] == ["describe", "pause", "describe", "resume"]

    asyncio.run(switch())


def test_a_failed_command_stops_the_drill(monkeypatch, tmp_path):
    (tmp_path / "gcloud").write_text("#!/bin/sh\necho 'no permission' >&2\nexit 1\n")
    (tmp_path / "gcloud").chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    with pytest.raises(LoadError, match="no permission"):
        asyncio.run(staging_drill.Cloud().empty_queue())
    with pytest.raises(LoadError, match="no permission"):
        asyncio.run(staging_drill.Cloud().restart_database())


def test_a_restart_lasts_until_google_says_it_is_done(monkeypatch):
    monkeypatch.setattr(staging_drill, "SECONDS_BETWEEN_TRIES", 0)
    replies, asked = ["operation-1", "PENDING", "RUNNING", "DONE"], []

    class Recorded(staging_drill.Cloud):
        async def _gcloud(self, *arguments):
            asked.append(arguments)
            return replies[len(asked) - 1]

    asyncio.run(Recorded().restart_database())
    assert "--async" in asked[0] and len(asked) == 4
    assert all("operation-1" in arguments for arguments in asked[1:])
