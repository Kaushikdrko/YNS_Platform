"""Status changes for transcription jobs.

Polling, cancelling and the upload request can all work on one job at once, and
each may have waited on Google since it last read the row. So a status is never
decided from a loaded object: every change is one UPDATE that names the statuses
it may leave. If it changes no row, another request won and the caller reads the
job again. Completed, failed and cancelled are never named, so they are final.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import SpeechTranscriptionJob
from app.services.transcription_jobs import (
    CANCELLED,
    COMPLETED,
    FAILED,
    PENDING,
    PROCESSING,
)

# A job is pending while one request uploads the audio and starts the Google
# operation. The upload stops retrying after 120 s and its last attempt may wait
# 60 s more; the start call waits at most 30 s. That is about 3.5 minutes, so a
# job still pending after 5 was almost certainly abandoned by a crash. These are
# not hard limits (the upload timeout is per socket wait), which is why a late
# request must also fail to move the job on.
PENDING_TIMEOUT = timedelta(minutes=5)

UPLOAD_FAILED_MESSAGE = "Unable to transcribe this recording. Please try again."
TRANSCRIPTION_FAILED_MESSAGE = "Transcription failed. Please record your answer again."


def expire_stale_pending(db: Session, *criteria) -> list[str]:
    """Fail matching jobs left pending too long; return their audio paths.

    The caller commits, then deletes the audio.
    """
    now = datetime.now(timezone.utc)
    statement = (
        update(SpeechTranscriptionJob)
        .where(
            SpeechTranscriptionJob.status == PENDING,
            SpeechTranscriptionJob.created_at <= now - PENDING_TIMEOUT,
            *criteria,
        )
        .values(status=FAILED, error_message=UPLOAD_FAILED_MESSAGE, updated_at=now)
        .returning(SpeechTranscriptionJob.storage_path)
        .execution_options(synchronize_session=False)
    )
    return list(db.execute(statement).scalars())


def mark_processing(db: Session, job_id: str, operation_name: str) -> bool:
    """False if the job was cancelled, failed or left pending too long."""
    cutoff = datetime.now(timezone.utc) - PENDING_TIMEOUT
    return _change_status(
        db,
        job_id,
        (PENDING,),
        PROCESSING,
        SpeechTranscriptionJob.created_at > cutoff,
        operation_name=operation_name,
    )


def mark_completed(db: Session, job_id: str, transcript: str) -> bool:
    return _change_status(
        db,
        job_id,
        (PROCESSING,),
        COMPLETED,
        transcript=transcript,
        error_message=None,
        completed_at=datetime.now(timezone.utc),
    )


def mark_failed(
    db: Session,
    job_id: str,
    message: str,
    *,
    from_statuses: tuple[str, ...] = (PROCESSING,),
) -> bool:
    return _change_status(
        db, job_id, from_statuses, FAILED, transcript=None, error_message=message
    )


def mark_cancelled(db: Session, job_id: str) -> bool:
    return _change_status(
        db,
        job_id,
        (PENDING, PROCESSING),
        CANCELLED,
        transcript=None,
        error_message=None,
    )


def read_job(db: Session, job_id: str) -> SpeechTranscriptionJob | None:
    """The job as it is now, or None if it has been purged."""
    return db.get(SpeechTranscriptionJob, job_id, populate_existing=True)


def _change_status(
    db: Session,
    job_id: str,
    from_statuses: tuple[str, ...],
    to_status: str,
    *criteria,
    **values,
) -> bool:
    """Apply and commit one conditional change. True if this request made it."""
    statement = (
        update(SpeechTranscriptionJob)
        .where(
            SpeechTranscriptionJob.id == job_id,
            SpeechTranscriptionJob.status.in_(from_statuses),
            *criteria,
        )
        .values(status=to_status, updated_at=datetime.now(timezone.utc), **values)
        .execution_options(synchronize_session=False)
    )
    changed = db.execute(statement).rowcount == 1
    db.commit()
    return changed
