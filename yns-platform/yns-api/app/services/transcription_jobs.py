import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import SpeechTranscriptionJob

MAX_AUDIO_SIZE_BYTES = 25 * 1024 * 1024
MAX_AUDIO_DURATION_MS = 5 * 60 * 1000
JOB_RETENTION = timedelta(hours=24)

PENDING = "pending"
PROCESSING = "processing"
COMPLETED = "completed"
FAILED = "failed"
CANCELLED = "cancelled"

@dataclass(frozen=True)
class ExpiredTranscriptionArtifact:
    storage_path: str
    operation_name: str | None


def build_voice_object_path(user_id: str, session_id: str, job_id: str) -> str:
    """Build a server-controlled object path; never accept a client path."""
    normalized = [str(uuid.UUID(value)) for value in (user_id, session_id, job_id)]
    return f"transcriptions/{normalized[0]}/{normalized[1]}/{normalized[2]}.wav"


def create_transcription_job(
    db: Session,
    *,
    user_id: str,
    session_id: str,
    audio_size_bytes: int,
    audio_duration_ms: int,
    now: datetime | None = None,
) -> SpeechTranscriptionJob:
    if not 0 < audio_size_bytes <= MAX_AUDIO_SIZE_BYTES:
        raise ValueError("Audio must be between 1 byte and 25 MiB.")
    if not 0 < audio_duration_ms <= MAX_AUDIO_DURATION_MS:
        raise ValueError("Audio must be between 1 millisecond and 5 minutes.")

    created_at = now or datetime.now(timezone.utc)
    job_id = str(uuid.uuid4())
    job = SpeechTranscriptionJob(
        id=job_id,
        user_id=user_id,
        session_id=session_id,
        storage_path=build_voice_object_path(user_id, session_id, job_id),
        status=PENDING,
        audio_size_bytes=audio_size_bytes,
        audio_duration_ms=audio_duration_ms,
        created_at=created_at,
        updated_at=created_at,
        expires_at=created_at + JOB_RETENTION,
    )
    db.add(job)
    db.flush()
    return job


def get_owned_transcription_job(
    db: Session,
    *,
    job_id: str,
    user_id: str,
    session_id: str,
) -> SpeechTranscriptionJob | None:
    return (
        db.query(SpeechTranscriptionJob)
        .filter(
            SpeechTranscriptionJob.id == job_id,
            SpeechTranscriptionJob.user_id == user_id,
            SpeechTranscriptionJob.session_id == session_id,
        )
        .first()
    )


def purge_expired_transcription_jobs(
    db: Session,
    *,
    now: datetime | None = None,
) -> list[ExpiredTranscriptionArtifact]:
    """Delete expired metadata and return information for cloud cleanup."""
    cutoff = now or datetime.now(timezone.utc)
    expired_jobs = (
        db.query(SpeechTranscriptionJob)
        .filter(SpeechTranscriptionJob.expires_at <= cutoff)
        .order_by(SpeechTranscriptionJob.expires_at.asc())
        .limit(100)
        .all()
    )

    artifacts = [
        ExpiredTranscriptionArtifact(
            storage_path=job.storage_path,
            operation_name=job.operation_name,
        )
        for job in expired_jobs
    ]

    for job in expired_jobs:
        db.delete(job)

    db.flush()
    return artifacts
