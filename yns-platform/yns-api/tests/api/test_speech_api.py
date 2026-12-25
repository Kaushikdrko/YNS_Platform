import io
import wave
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select, update
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from app.api.speech import router as speech_router
from app.api.speech import service
from app.database import get_db
from app.dependencies import get_current_student
from app.main import app
from app.models import InterviewSession, SpeechTranscriptionJob
from app.services.speech_transcription import SpeechTranscriptionError, TranscriptionResult

USER_ID = "239480b0-bb7a-4beb-85d5-ed5d50a3c1b3"
SESSION_ID = "47261ccc-a824-4526-9150-b37fbeb640d9"
JOB_ID = "11111111-1111-4111-8111-111111111111"
URL = f"/api/sessions/{SESSION_ID}/transcriptions"
JOB_URL = f"{URL}/{JOB_ID}"
OPERATION = "projects/test/operations/123"
STORAGE_PATH = f"transcriptions/{USER_ID}/{SESSION_ID}/{JOB_ID}.wav"


@compiles(UUID, "sqlite")
def _uuid_as_text(_type, _compiler, **_kwargs):
    # SQLite reads a column declared "UUID" as numeric and mangles all-digit ids.
    return "CHAR(32)"


def _wav_bytes(duration_seconds: int = 1) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as recording:
        recording.setnchannels(1)
        recording.setsampwidth(2)
        recording.setframerate(16_000)
        recording.writeframes(bytes(16_000 * 2 * duration_seconds))
    return buffer.getvalue()


def _query(first_result):
    query = Mock()
    query.filter.return_value = query
    query.with_for_update.return_value = query
    query.first.return_value = first_result
    return query


def _db(*, owned_session=True):
    db = Mock()
    db.query.return_value = _query(object() if owned_session else None)
    return db


class _SqliteSession(Session):
    """Jobs are real rows. The interview session is taken to exist and be owned."""

    def query(self, *entities, **kwargs):
        if entities == (InterviewSession,):
            return _query(object())
        return super().query(*entities, **kwargs)


@pytest.fixture
def jobs(tmp_path):
    """A job table with real conditional UPDATEs, one connection per session.

    SQLite locks the whole file while a write is uncommitted, so a request that
    held one across a call to Google would block the request made inside it.
    """
    engine = create_engine(
        f"sqlite:///{tmp_path / 'jobs.db'}",
        connect_args={"check_same_thread": False, "timeout": 1},
    )
    SpeechTranscriptionJob.__table__.create(engine)
    store = SimpleNamespace(engine=engine, request_sessions=[])

    def request_db():
        with _SqliteSession(engine) as db:
            store.request_sessions.append(db)
            yield db

    app.dependency_overrides[get_current_student] = lambda: USER_ID
    app.dependency_overrides[get_db] = request_db
    yield store
    engine.dispose()


@pytest.fixture
def google(monkeypatch, jobs):
    """Fake Google calls. Each checks that no transaction is open around it."""

    def fake(name, **kwargs):
        mock = Mock(**kwargs)

        def call(*args):
            assert not jobs.request_sessions[-1].in_transaction()
            return mock(*args)

        monkeypatch.setattr(speech_router, name, call)
        return mock

    return SimpleNamespace(
        upload=fake("upload_audio", return_value="gs://private-bucket/private.wav"),
        start=fake("start_transcription", return_value=OPERATION),
        poll=fake("poll_transcription", return_value=TranscriptionResult(done=False)),
        cancel=fake("cancel_transcription"),
        delete=fake("delete_audio"),
    )


def _add(jobs, **kwargs) -> None:
    with Session(jobs.engine) as db:
        db.add(_job(**kwargs))
        db.commit()


def _stored(jobs, job_id: str = JOB_ID) -> SpeechTranscriptionJob:
    with Session(jobs.engine) as db:
        return db.get(SpeechTranscriptionJob, job_id)


def _all_jobs(jobs) -> list[SpeechTranscriptionJob]:
    with Session(jobs.engine) as db:
        return list(db.scalars(select(SpeechTranscriptionJob)))


def _age(jobs, age: timedelta) -> None:
    with Session(jobs.engine) as db:
        db.execute(
            update(SpeechTranscriptionJob).values(
                created_at=datetime.now(timezone.utc) - age
            )
        )
        db.commit()


def _upload(client):
    return client.post(URL, files={"file": ("answer.wav", _wav_bytes(), "audio/wav")})


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def disable_expired_cleanup(monkeypatch):
    monkeypatch.setattr(speech_router, "_cleanup_expired_jobs", lambda _db: None)


def _authorize(db):
    app.dependency_overrides[get_current_student] = lambda: USER_ID
    app.dependency_overrides[get_db] = lambda: db


def _job(
    status: str = "processing",
    *,
    operation_name: str | None = OPERATION,
    age: timedelta = timedelta(),
) -> SpeechTranscriptionJob:
    now = datetime.now(timezone.utc) - age
    return SpeechTranscriptionJob(
        id=JOB_ID,
        user_id=USER_ID,
        session_id=SESSION_ID,
        storage_path=STORAGE_PATH,
        operation_name=operation_name,
        status=status,
        audio_size_bytes=len(_wav_bytes()),
        audio_duration_ms=1_000,
        created_at=now,
        updated_at=now,
        expires_at=now + timedelta(hours=24),
    )


def test_anonymous_upload_is_rejected(client):
    response = client.post(
        URL,
        files={"file": ("answer.wav", _wav_bytes(), "audio/wav")},
    )
    assert response.status_code == 401


def test_session_must_belong_to_current_user(client):
    _authorize(_db(owned_session=False))
    response = client.post(
        URL,
        files={"file": ("answer.wav", _wav_bytes(), "audio/wav")},
    )
    assert response.status_code == 404


def test_non_wav_content_type_is_rejected(client):
    _authorize(_db())
    response = client.post(
        URL,
        files={"file": ("answer.mp3", b"not audio", "audio/mpeg")},
    )
    assert response.status_code == 415


def test_malformed_wav_is_rejected(client):
    _authorize(_db())
    response = client.post(
        URL,
        files={"file": ("answer.wav", b"not a wav", "audio/wav")},
    )
    assert response.status_code == 400


def test_valid_audio_starts_private_transcription(client, jobs, google):
    response = _upload(client)

    assert response.status_code == 202
    assert response.json()["status"] == "processing"
    assert "storage_path" not in response.json()
    assert "operation_name" not in response.json()
    google.upload.assert_called_once()
    google.start.assert_called_once_with("gs://private-bucket/private.wav")
    google.delete.assert_not_called()


@pytest.mark.parametrize(
    ("status", "age"),
    [("pending", timedelta(minutes=4)), ("processing", timedelta(minutes=30))],
)
def test_second_active_job_is_rejected(client, jobs, google, status, age):
    _add(jobs, status=status, age=age)

    assert _upload(client).status_code == 409
    assert _stored(jobs).status == status
    google.upload.assert_not_called()


def test_abandoned_pending_job_no_longer_blocks_recording(client, jobs, google):
    _add(jobs, status="pending", operation_name=None, age=timedelta(minutes=6))

    response = _upload(client)

    assert response.status_code == 202
    assert response.json()["status"] == "processing"
    assert _stored(jobs).status == "failed"
    google.delete.assert_called_once_with(STORAGE_PATH)


def test_polling_an_abandoned_pending_job_reports_failure(client, jobs, google):
    _add(jobs, status="pending", operation_name=None, age=timedelta(minutes=6))

    response = client.get(JOB_URL)

    assert response.json()["status"] == "failed"
    assert response.json()["error"] == (
        "Unable to transcribe this recording. Please try again."
    )
    google.delete.assert_called_once_with(STORAGE_PATH)


@pytest.mark.parametrize("noticed", [True, False])
def test_slow_upload_cannot_revive_an_abandoned_job(client, jobs, google, noticed):
    def slow_upload(*_args):
        _age(jobs, timedelta(minutes=6))
        if noticed:
            [job] = _all_jobs(jobs)
            assert client.get(f"{URL}/{job.id}").json()["status"] == "failed"
        google.delete.reset_mock()  # Count only what the late request deletes.
        return "gs://private-bucket/private.wav"

    google.upload.side_effect = slow_upload

    response = _upload(client)

    assert response.status_code == 202
    assert response.json()["status"] == "failed"
    [job] = _all_jobs(jobs)
    assert job.status == "failed"
    assert job.operation_name is None
    google.cancel.assert_called_once_with(OPERATION)
    google.delete.assert_called_once_with(job.storage_path)


def test_job_cancelled_during_upload_stays_cancelled(client, jobs, google):
    def cancel_during_start(_uri):
        [job] = _all_jobs(jobs)
        assert client.delete(f"{URL}/{job.id}").status_code == 204
        return OPERATION

    google.start.side_effect = cancel_during_start

    response = _upload(client)

    assert response.json()["status"] == "cancelled"
    assert _all_jobs(jobs)[0].status == "cancelled"
    google.cancel.assert_called_once_with(OPERATION)


def test_rejected_start_is_cleaned_up_even_if_the_job_is_gone(client, jobs, google):
    def purged_during_start(_uri):
        with Session(jobs.engine) as db:
            db.execute(delete(SpeechTranscriptionJob))
            db.commit()
        return OPERATION

    google.start.side_effect = purged_during_start

    assert _upload(client).status_code == 404
    google.cancel.assert_called_once_with(OPERATION)
    google.delete.assert_called_once()


def test_upload_error_after_a_cancel_returns_the_cancel(client, jobs, google):
    def cancel_then_fail(*_args):
        [job] = _all_jobs(jobs)
        assert client.delete(f"{URL}/{job.id}").status_code == 204
        google.delete.reset_mock()
        raise RuntimeError("storage detail")

    google.upload.side_effect = cancel_then_fail

    response = _upload(client)

    assert response.status_code == 202
    assert response.json()["status"] == "cancelled"
    google.delete.assert_called_once_with(_all_jobs(jobs)[0].storage_path)


def test_poll_error_after_a_cancel_returns_the_cancel(client, jobs, google):
    _add(jobs)

    def cancel_then_fail(_operation):
        assert client.delete(JOB_URL).status_code == 204
        raise RuntimeError("temporary outage")

    google.poll.side_effect = cancel_then_fail

    response = client.get(JOB_URL)

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


@pytest.mark.parametrize("final", ["completed", "failed", "cancelled"])
def test_final_status_never_changes(jobs, final):
    _add(jobs, status=final, age=timedelta(minutes=6))

    with Session(jobs.engine) as db:
        assert not service.mark_processing(db, JOB_ID, "operations/2")
        assert not service.mark_completed(db, JOB_ID, "Another answer.")
        assert not service.mark_failed(
            db, JOB_ID, "Error.", from_statuses=("pending", "processing")
        )
        assert not service.mark_cancelled(db, JOB_ID)
        assert service.expire_stale_pending(db) == []
        db.commit()

    stored = _stored(jobs)
    assert (stored.status, stored.transcript, stored.error_message) == (final, None, None)


def test_pending_job_cannot_skip_to_completed(jobs):
    _add(jobs, status="pending", operation_name=None)

    with Session(jobs.engine) as db:
        assert not service.mark_completed(db, JOB_ID, "An answer.")

    assert _stored(jobs).status == "pending"


def test_failed_upload_fails_the_job(client, jobs, google):
    google.upload.side_effect = RuntimeError("storage detail")

    response = _upload(client)

    assert response.status_code == 502
    assert "storage detail" not in response.text
    [job] = _all_jobs(jobs)
    assert job.status == "failed"
    google.delete.assert_called_once_with(job.storage_path)


def test_anonymous_poll_and_cancel_are_rejected(client):
    assert client.get(JOB_URL).status_code == 401
    assert client.delete(JOB_URL).status_code == 401


def test_poll_only_returns_jobs_owned_by_current_user(client, monkeypatch):
    _authorize(Mock())
    monkeypatch.setattr(speech_router, "get_owned_transcription_job", Mock(return_value=None))

    assert client.get(JOB_URL).status_code == 404


def test_poll_returns_processing_while_google_is_not_done(client, jobs, google):
    _add(jobs)

    response = client.get(JOB_URL)

    assert response.status_code == 200
    assert response.json()["status"] == "processing"
    assert response.json()["transcript"] is None
    google.poll.assert_called_once_with(OPERATION)


def test_poll_persists_transcript_and_deletes_audio_when_done(client, jobs, google):
    _add(jobs)
    google.poll.return_value = TranscriptionResult(done=True, transcript="My answer.")

    response = client.get(JOB_URL)

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["transcript"] == "My answer."
    assert "operation_name" not in response.json()
    assert _stored(jobs).transcript == "My answer."
    google.delete.assert_called_once_with(STORAGE_PATH)


def test_terminal_speech_failure_returns_only_safe_error(client, jobs, google):
    _add(jobs)
    google.poll.side_effect = SpeechTranscriptionError("provider detail")

    response = client.get(JOB_URL)

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["error"] == (
        "Transcription failed. Please record your answer again."
    )
    assert "provider detail" not in response.text


def test_temporary_poll_failure_can_be_retried(client, jobs, google):
    _add(jobs)
    google.poll.side_effect = RuntimeError("temporary outage")

    response = client.get(JOB_URL)

    assert response.status_code == 503
    assert _stored(jobs).status == "processing"
    assert "temporary outage" not in response.text


def test_processing_job_can_be_cancelled(client, jobs, google):
    _add(jobs)

    response = client.delete(JOB_URL)

    assert response.status_code == 204
    assert _stored(jobs).status == "cancelled"
    google.cancel.assert_called_once_with(OPERATION)
    google.delete.assert_called_once_with(STORAGE_PATH)


def test_completed_job_cannot_be_cancelled(client, jobs, google):
    _add(jobs, status="completed")

    assert client.delete(JOB_URL).status_code == 409
    assert _stored(jobs).status == "completed"
    google.delete.assert_not_called()


@pytest.mark.parametrize(
    "outcome",
    [
        TranscriptionResult(done=False),
        TranscriptionResult(done=True, transcript="Too late."),
        SpeechTranscriptionError("cancelled"),
    ],
)
def test_cancel_that_lands_during_a_poll_wins(client, jobs, google, outcome):
    _add(jobs)

    def cancel_then_answer(_operation):
        assert client.delete(JOB_URL).status_code == 204
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    google.poll.side_effect = cancel_then_answer

    response = client.get(JOB_URL)

    assert response.json()["status"] == "cancelled"
    assert response.json()["transcript"] is None
    stored = _stored(jobs)
    assert (stored.status, stored.transcript) == ("cancelled", None)


def test_poll_during_cancel_sees_the_job_already_cancelled(client, jobs, google):
    _add(jobs)
    seen = []
    google.cancel.side_effect = lambda _operation: seen.append(
        client.get(JOB_URL).json()["status"]
    )

    assert client.delete(JOB_URL).status_code == 204
    assert seen == ["cancelled"]
    google.poll.assert_not_called()


@pytest.mark.parametrize(
    ("outcome", "final", "code"),
    [
        (TranscriptionResult(done=True, transcript="My answer."), "completed", 409),
        (SpeechTranscriptionError("failed"), "failed", 204),
    ],
)
def test_poll_that_finishes_first_beats_a_cancel(
    client, jobs, google, monkeypatch, outcome, final, code
):
    """The cancel has read ``processing`` when the poll saves its result."""
    _add(jobs)
    if isinstance(outcome, Exception):
        google.poll.side_effect = outcome
    else:
        google.poll.return_value = outcome
    read = speech_router.get_owned_transcription_job
    polled = []

    def read_then_poll(db, **kwargs):
        job = read(db, **kwargs)
        if not polled:
            polled.append(True)
            assert client.get(JOB_URL).json()["status"] == final
            # The inner request's session is finished; this one is current again.
            jobs.request_sessions.append(db)
        return job

    monkeypatch.setattr(speech_router, "get_owned_transcription_job", read_then_poll)

    assert client.delete(JOB_URL).status_code == code
    assert _stored(jobs).status == final
    google.cancel.assert_not_called()
