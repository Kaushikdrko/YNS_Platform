"""Report jobs: queue mode's record that a finished interview still needs its report.

A job is created with the finish, so a report is never forgotten. One worker at a time
holds it, by a lease that runs out if the worker dies. Gemini may still be called twice
for one report: a worker can get the reply and die before saving it.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import InterviewTurn, ReportJob, SessionReport
from app.services import scoring_queue
from app.services.session_store import lease_is_free, log_repeated_work

# Must outlast the worker's request timeout, which is 90 seconds.
REPORT_LEASE = timedelta(seconds=120)


def start(db: Session, session_id: str, turns: list[InterviewTurn]) -> None:
    """Create the job, or restart a failed one, in the caller's transaction.

    Answers that failed get another try. Lock the session and then ``turns`` first.
    Without an answer there is nothing to report on, so no job is created.
    """
    if not any((turn.answer_text or "").strip() for turn in turns):
        return
    now = datetime.now(timezone.utc)
    for turn in turns:
        if turn.evaluation_status == "failed":
            turn.evaluation_status = "pending"
        if turn.evaluation_status == "pending":
            # The caller queues these after its commit, so the sweep leaves them for now.
            turn.scoring_queued_at = now
            turn.scoring_requeues = 0

    job = db.get(ReportJob, session_id, with_for_update=True) or ReportJob(session_id=session_id)
    job.status = "pending"
    job.claimed_at = None
    job.queued_at = None
    job.requeues = 0
    job.error_code = None
    job.updated_at = now
    db.add(job)


def queue(session_id: str) -> None:
    """Queue the report if its job is still ``pending``. Safe to repeat.

    Not skipped while a worker holds the job: that worker may have seen an answer still
    waiting, and be about to give the job back.
    """
    with SessionLocal.begin() as db:
        marked = db.scalar(
            update(ReportJob)
            .where(ReportJob.session_id == session_id, ReportJob.status == "pending")
            .values(queued_at=datetime.now(timezone.utc))
            .execution_options(synchronize_session=False)
            .returning(ReportJob.session_id)
        )
    if marked is not None:
        scoring_queue.add_report_task(session_id)


def is_pending(session_id: str) -> bool:
    with SessionLocal() as db:
        job = db.get(ReportJob, session_id)
        return job is not None and job.status == "pending"


def claim(session_id: str) -> datetime | None:
    """Keep other workers off a pending job. None if one holds it, or there is none."""
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as db:
        previous = db.scalar(select(ReportJob.claimed_at).where(ReportJob.session_id == session_id))
        claimed = db.scalar(
            update(ReportJob)
            .where(
                ReportJob.session_id == session_id,
                ReportJob.status == "pending",
                lease_is_free(ReportJob.claimed_at, now, REPORT_LEASE),
            )
            .values(claimed_at=now)
            .execution_options(synchronize_session=False)
            .returning(ReportJob.session_id)
        )
    if claimed is None:
        return None
    if previous is not None:
        log_repeated_work("report", session_id=session_id)
    return now


def release(session_id: str, claimed_at: datetime) -> None:
    """Give the job back, still ``pending``."""
    _update_claimed(session_id, claimed_at)


def finish(
    session_id: str,
    claimed_at: datetime,
    status: Literal["ready", "failed"],
    error_code: str | None = None,
) -> bool:
    """False, changing nothing, if another worker or the sweep has taken over the job."""
    return _update_claimed(session_id, claimed_at, status=status, error_code=error_code)


def _update_claimed(session_id: str, claimed_at: datetime, **values: Any) -> bool:
    with SessionLocal.begin() as db:
        updated = db.scalar(
            update(ReportJob)
            .where(
                ReportJob.session_id == session_id,
                ReportJob.status == "pending",
                ReportJob.claimed_at == claimed_at,
            )
            .values(claimed_at=None, updated_at=datetime.now(timezone.utc), **values)
            .execution_options(synchronize_session=False)
            .returning(ReportJob.session_id)
        )
        return updated is not None


def get_status(session_id: str) -> dict[str, str | None]:
    with SessionLocal() as db:
        # The job first. The other way round, a report saved between the two reads would
        # leave a job that says "ready" with no report.
        job = db.get(ReportJob, session_id)
        if db.get(SessionReport, session_id) is not None:
            return {"status": "ready", "error_code": None}
    if job is None or job.status == "ready":
        return {"status": "none", "error_code": None}
    return {"status": job.status, "error_code": job.error_code}
