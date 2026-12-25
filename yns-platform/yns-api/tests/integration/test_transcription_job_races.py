"""Transcription status changes that reach PostgreSQL at the same moment."""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from queue import Queue
from threading import Barrier

import pytest
from sqlalchemy import text, update
from sqlalchemy.orm import Session

from app.api.speech import service
from app.models import AppUser, InterviewSession, SpeechTranscriptionJob
from app.services.transcription_jobs import create_transcription_job

pytestmark = pytest.mark.database

AT_ONCE = 20


@pytest.fixture
def interview(database):
    """User and session ids for a new interview."""
    with database.begin() as connection:
        connection.execute(text(f"ALTER DATABASE {database.url.database} SET lock_timeout = '10s'"))

    user_id, session_id = str(uuid.uuid4()), str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    with Session(database) as db:
        db.add(AppUser(id=user_id, email="maya@example.org", user_type="college_student", created_at=now, updated_at=now))
        db.flush()
        db.add(InterviewSession(id=session_id, user_id=user_id, session_type="behavioral", status="in_progress", session_plan={}, started_at=now, created_at=now))
        db.commit()
    return user_id, session_id


def new_job(database, interview, age=None):
    user_id, session_id = interview
    with Session(database) as db:
        job = create_transcription_job(
            db,
            user_id=user_id,
            session_id=session_id,
            audio_size_bytes=1_000,
            audio_duration_ms=1_000,
            now=datetime.now(timezone.utc) - age if age else None,
        )
        job_id = job.id
        db.commit()
    return job_id


def at_once(database, changes):
    """Run each change in its own transaction, all starting together."""
    start = Barrier(len(changes))

    def run(change):
        with Session(database) as db:
            db.connection()  # Connect first so the updates really overlap.
            start.wait(timeout=10)
            return change(db)

    with ThreadPoolExecutor(len(changes)) as pool:
        return list(pool.map(run, changes))


def stored(database, job_id):
    with Session(database) as db:
        return db.get(SpeechTranscriptionJob, job_id)


def wait_until_blocked(database, pid, blocker):
    """Return once PostgreSQL reports that ``pid`` waits on ``blocker``'s lock."""
    deadline = time.monotonic() + 5
    query = text("SELECT :blocker = ANY(pg_blocking_pids(:pid))")
    with database.connect() as connection:
        while not connection.scalar(query, {"pid": pid, "blocker": blocker}):
            assert time.monotonic() < deadline, "The update never waited on the lock."
            time.sleep(0.02)


def test_only_one_of_many_completes_and_cancels_wins(database, interview):
    job_id = new_job(database, interview)
    with Session(database) as db:
        assert service.mark_processing(db, job_id, "operations/1")

    def complete(db):
        return "completed" if service.mark_completed(db, job_id, "An answer.") else None

    def cancel(db):
        return "cancelled" if service.mark_cancelled(db, job_id) else None

    results = at_once(database, [complete, cancel] * (AT_ONCE // 2))

    [winner] = [result for result in results if result]
    job = stored(database, job_id)
    assert job.status == winner
    assert job.transcript == ("An answer." if winner == "completed" else None)


def test_expiry_and_a_late_start_never_revive_an_old_job(database, interview):
    job_id = new_job(database, interview, age=service.PENDING_TIMEOUT)

    def expire(db):
        paths = service.expire_stale_pending(db, SpeechTranscriptionJob.id == job_id)
        db.commit()
        return len(paths)

    def start(db):
        return int(service.mark_processing(db, job_id, "operations/1"))

    results = at_once(database, [expire, start] * (AT_ONCE // 2))

    assert sum(results[0::2]) == 1
    assert sum(results[1::2]) == 0
    assert stored(database, job_id).status == "failed"


def test_start_waits_for_an_uncommitted_cancel_and_then_loses(database, interview):
    job_id = new_job(database, interview)
    with Session(database) as cancelling, ThreadPoolExecutor(1) as pool:
        blocker = cancelling.scalar(text("SELECT pg_backend_pid()"))
        cancelling.execute(
            update(SpeechTranscriptionJob)
            .where(SpeechTranscriptionJob.id == job_id)
            .values(status="cancelled")
        )

        waiter = Queue()

        def start():
            with Session(database) as db:
                waiter.put(db.scalar(text("SELECT pg_backend_pid()")))
                return service.mark_processing(db, job_id, "operations/1")

        started = pool.submit(start)
        wait_until_blocked(database, waiter.get(timeout=10), blocker)
        cancelling.commit()
        assert started.result(timeout=10) is False

    assert stored(database, job_id).status == "cancelled"
