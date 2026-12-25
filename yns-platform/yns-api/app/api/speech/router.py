import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.speech import service
from app.api.speech.audio import validate_wav
from app.api.speech.models import TranscriptionJobResponse
from app.database import get_db
from app.dependencies import get_current_student
from app.models import InterviewSession, SpeechTranscriptionJob
from app.services.speech_transcription import (
    SpeechTranscriptionError,
    cancel_transcription,
    delete_audio,
    poll_transcription,
    start_transcription,
    upload_audio,
)
from app.services.transcription_jobs import (
    COMPLETED,
    MAX_AUDIO_SIZE_BYTES,
    PENDING,
    PROCESSING,
    create_transcription_job,
    get_owned_transcription_job,
    purge_expired_transcription_jobs,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/sessions/{session_id}/transcriptions",
    tags=["speech"],
)

ALLOWED_AUDIO_TYPES = frozenset({"audio/wav", "audio/x-wav"})


def _response(job: SpeechTranscriptionJob) -> TranscriptionJobResponse:
    return TranscriptionJobResponse(
        job_id=job.id,
        status=job.status,
        transcript=job.transcript,
        error=job.error_message,
        expires_at=job.expires_at,
    )


def _delete_audio_safely(storage_path: str) -> None:
    try:
        delete_audio(storage_path)
    except Exception:
        logger.exception("Failed to delete temporary transcription audio.")


def _cancel_operation_safely(operation_name: str) -> None:
    try:
        cancel_transcription(operation_name)
    except Exception:
        logger.exception("Failed to cancel Google transcription operation.")


def _cleanup_expired_jobs(db: Session) -> None:
    artifacts = purge_expired_transcription_jobs(db)
    if not artifacts:
        return

    db.commit()
    for artifact in artifacts:
        if artifact.operation_name:
            _cancel_operation_safely(artifact.operation_name)
        _delete_audio_safely(artifact.storage_path)


def _require_job(job: SpeechTranscriptionJob | None) -> SpeechTranscriptionJob:
    if job is None:
        raise HTTPException(status_code=404, detail="Transcription job not found.")
    return job


def _owned_job(
    db: Session, *, job_id: str, user_id: str, session_id: str
) -> SpeechTranscriptionJob:
    """The caller's job, failed first if it was left pending too long."""
    job = _require_job(
        get_owned_transcription_job(
            db, job_id=job_id, user_id=user_id, session_id=session_id
        )
    )
    if job.status != PENDING:
        return job

    stale_paths = service.expire_stale_pending(db, SpeechTranscriptionJob.id == job_id)
    db.commit()
    for path in stale_paths:
        _delete_audio_safely(path)
    return _require_job(service.read_job(db, job_id))


@router.post(
    "",
    response_model=TranscriptionJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_transcription(
    session_id: UUID,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_student),
    db: Session = Depends(get_db),
) -> TranscriptionJobResponse:
    _cleanup_expired_jobs(db)
    session_id_value = str(session_id)

    session = (
        db.query(InterviewSession)
        .filter(
            InterviewSession.id == session_id_value,
            InterviewSession.user_id == user_id,
            InterviewSession.status == "in_progress",
        )
        .with_for_update()
        .first()
    )
    if session is None:
        raise HTTPException(
            status_code=404,
            detail="Interview session not found.",
        )

    if file.content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(
            status_code=415,
            detail="Recording must be a WAV file.",
        )

    audio_bytes = file.file.read(MAX_AUDIO_SIZE_BYTES + 1)

    try:
        metadata = validate_wav(audio_bytes)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    stale_paths = service.expire_stale_pending(
        db,
        SpeechTranscriptionJob.user_id == user_id,
        SpeechTranscriptionJob.session_id == session_id_value,
    )

    active_job = (
        db.query(SpeechTranscriptionJob)
        .filter(
            SpeechTranscriptionJob.user_id == user_id,
            SpeechTranscriptionJob.session_id == session_id_value,
            SpeechTranscriptionJob.status.in_([PENDING, PROCESSING]),
            SpeechTranscriptionJob.expires_at > datetime.now(timezone.utc),
        )
        .first()
    )
    if active_job is not None:
        raise HTTPException(
            status_code=409,
            detail="A transcription is already processing for this interview.",
        )

    job = create_transcription_job(
        db,
        user_id=user_id,
        session_id=session_id_value,
        audio_size_bytes=metadata.size_bytes,
        audio_duration_ms=metadata.duration_ms,
    )
    # Read before committing: reading afterwards would reopen a transaction and
    # hold it through the calls to Google.
    job_id = job.id
    storage_path = job.storage_path
    db.commit()

    operation_name = None
    try:
        gcs_uri = upload_audio(storage_path, audio_bytes)
        operation_name = start_transcription(gcs_uri)
        started = service.mark_processing(db, job_id, operation_name)
        if not started:
            # Cancelled, or so slow that the job counts as abandoned.
            service.expire_stale_pending(db, SpeechTranscriptionJob.id == job_id)
            db.commit()
        job = service.read_job(db, job_id)

    except Exception:
        logger.exception(
            "Failed to start transcription job %s.",
            job_id,
        )
        db.rollback()

        decided_elsewhere = None
        try:
            failed_here = service.mark_failed(
                db,
                job_id,
                service.UPLOAD_FAILED_MESSAGE,
                from_statuses=(PENDING, PROCESSING),
            )
            if not failed_here:
                current = service.read_job(db, job_id)
                if current is not None and current.status not in {PENDING, PROCESSING}:
                    decided_elsewhere = _response(current)
                db.commit()  # End the read before any cleanup call.
        except Exception:
            db.rollback()
            logger.exception(
                "Failed to record transcription failure for job %s.",
                job_id,
            )

        if operation_name:
            _cancel_operation_safely(operation_name)
        _delete_audio_safely(storage_path)

        if decided_elsewhere is not None:
            return decided_elsewhere

        raise HTTPException(
            status_code=502,
            detail="Unable to start transcription. Please try again.",
        )

    else:
        response = None if job is None else _response(job)
        db.commit()  # End the read before any cleanup call.
        if not started:
            _cancel_operation_safely(operation_name)
            _delete_audio_safely(storage_path)
        if response is None:  # The job was purged: clean up first, then say so.
            raise HTTPException(status_code=404, detail="Transcription job not found.")
        return response

    finally:
        for path in stale_paths:
            _delete_audio_safely(path)


@router.get(
    "/{job_id}",
    response_model=TranscriptionJobResponse,
)
def get_transcription(
    session_id: UUID,
    job_id: UUID,
    user_id: str = Depends(get_current_student),
    db: Session = Depends(get_db),
) -> TranscriptionJobResponse:
    _cleanup_expired_jobs(db)
    job = _owned_job(
        db,
        job_id=str(job_id),
        user_id=user_id,
        session_id=str(session_id),
    )

    if job.status != PROCESSING:
        return _response(job)

    job_id_value = job.id
    storage_path = job.storage_path
    operation_name = job.operation_name
    db.commit()  # No transaction stays open while Google is asked.

    if not operation_name:
        service.mark_failed(db, job_id_value, service.TRANSCRIPTION_FAILED_MESSAGE)
    else:
        try:
            result = poll_transcription(operation_name)

        except SpeechTranscriptionError:
            service.mark_failed(db, job_id_value, service.TRANSCRIPTION_FAILED_MESSAGE)

        except Exception as exc:
            logger.exception(
                "Unable to poll transcription job %s.",
                job_id_value,
            )
            current = _require_job(service.read_job(db, job_id_value))
            if current.status != PROCESSING:
                return _response(current)  # Another request has already decided.
            raise HTTPException(
                status_code=503,
                detail="Transcription status is temporarily unavailable.",
            ) from exc

        else:
            if not result.done:
                # It may have been cancelled while Google was answering.
                return _response(_require_job(service.read_job(db, job_id_value)))

            transcript = (result.transcript or "").strip()
            if transcript:
                service.mark_completed(db, job_id_value, transcript)
            else:
                service.mark_failed(
                    db, job_id_value, service.TRANSCRIPTION_FAILED_MESSAGE
                )

    # The job is final now, whether this request or another one decided it.
    _delete_audio_safely(storage_path)
    return _response(_require_job(service.read_job(db, job_id_value)))


@router.delete(
    "/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def cancel_transcription_job(
    session_id: UUID,
    job_id: UUID,
    user_id: str = Depends(get_current_student),
    db: Session = Depends(get_db),
) -> Response:
    _cleanup_expired_jobs(db)
    job_id_value = _owned_job(
        db,
        job_id=str(job_id),
        user_id=user_id,
        session_id=str(session_id),
    ).id

    cancelled_here = service.mark_cancelled(db, job_id_value)
    job = _require_job(service.read_job(db, job_id_value))
    job_status = job.status
    storage_path = job.storage_path
    operation_name = job.operation_name
    db.commit()

    if job_status == COMPLETED:
        raise HTTPException(
            status_code=409,
            detail="A completed transcription cannot be cancelled.",
        )

    # Only after the cancel is saved, so a poll cannot mistake it for a failure.
    if cancelled_here and operation_name:
        _cancel_operation_safely(operation_name)
    _delete_audio_safely(storage_path)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
