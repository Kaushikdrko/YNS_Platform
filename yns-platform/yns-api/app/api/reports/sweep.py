"""Finding work whose task was lost, and queueing it again.

Cloud Tasks drops a task after its last attempt, and a task may never have been added at
all. The saved ``pending`` row is the record that the work is still to be done.

Overlapping runs share the rows out: each locks the ones it takes and skips those locked
by the other. Skipping never waits, so taking answers' locks without their session's lock
first can't deadlock. An unfinished interview is left alone, because the student may still
edit, and finishing it queues its answers.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import partial
from typing import Any

from sqlalchemy import exists, func, select

from app.api.reports.jobs import REPORT_LEASE
from app.api.sessions import scoring
from app.database import SessionLocal
from app.models import InterviewAttempt, InterviewSession, InterviewTurn, ReportJob, SessionReport
from app.services import scoring_queue
from app.services.session_store import SCORING_LEASE, lease_is_free

logger = logging.getLogger(__name__)

# How long work may wait after it was last queued before we treat its task as lost.
LOST_AFTER = timedelta(minutes=2)
MAX_REQUEUES = 3
# In one run. Reports and revisions go first and have a share of their own, so a steady
# supply of lost answers can't keep them waiting. Answers get whatever is left.
MAX_ROWS = 50
MAX_REPORTS = 10
MAX_REVISIONS = 10

# An answer with some text, waiting for its score.
_WAITING = (InterviewTurn.evaluation_status == "pending", InterviewTurn.answer_text.regexp_match(r"\S"))


def sweep() -> dict[str, int]:
    """Queue lost work again, or mark it ``failed`` after its last requeue."""
    if not scoring_queue.is_on():
        # Otherwise every row would use up its requeues without a task ever being sent.
        raise RuntimeError("The sweep needs SCORING_MODE=queue.")

    reports = _sweep_reports(MAX_REPORTS)
    _follow_up(reports)

    revisions = _sweep_revisions(MAX_REVISIONS)
    _follow_up(revisions)

    answers = _sweep_answers(MAX_ROWS - reports.rows - revisions.rows)
    _follow_up(answers)
    # The report goes ahead without the failed ones. If this stops here, the next run finds it.
    scoring.for_each({ids["session_id"] for ids in answers.gave_up}, scoring.queue_report_if_scored)

    steps = (reports, revisions, answers)
    return {
        "requeued": sum(len(step.tasks) for step in steps),
        "gave_up": sum(len(step.gave_up) for step in steps),
    }


@dataclass(frozen=True)
class _Swept:
    """What one short transaction did, to be acted on after its commit."""

    # Each adds one task.
    tasks: list[Callable[[], None]]
    # The IDs of each row marked ``failed``, for the log.
    gave_up: list[dict[str, Any]]

    @property
    def rows(self) -> int:
        return len(self.tasks) + len(self.gave_up)


def _follow_up(swept: _Swept) -> None:
    for ids in swept.gave_up:
        logger.error("sweep_gave_up", extra={"data": ids})
    scoring.for_each(swept.tasks, lambda add_task: add_task())


def _sweep_answers(limit: int) -> _Swept:
    now = datetime.now(timezone.utc)
    waiting_since = func.coalesce(
        InterviewTurn.scoring_queued_at, InterviewSession.completed_at, InterviewSession.created_at
    )
    with SessionLocal.begin() as db:
        turns = db.scalars(
            select(InterviewTurn)
            .join(InterviewSession, InterviewSession.id == InterviewTurn.session_id)
            .where(
                InterviewSession.status == "completed",
                *_WAITING,
                ~exists().where(SessionReport.session_id == InterviewTurn.session_id),
                lease_is_free(InterviewTurn.scoring_claimed_at, now, SCORING_LEASE),
                waiting_since <= now - LOST_AFTER,
            )
            .order_by(waiting_since)
            .limit(limit)
            .with_for_update(of=InterviewTurn, skip_locked=True)
        ).all()
        again, given_up = _requeue_or_fail(turns, now)
        return _Swept(
            [
                partial(scoring_queue.add_task, {
                    "id": turn.id, "session_id": turn.session_id,
                    "turn_index": turn.turn_index, "answer_version": turn.answer_version,
                })
                for turn in again
            ],
            [
                {"kind": "answer", "session_id": turn.session_id, "turn_index": turn.turn_index}
                for turn in given_up
            ],
        )


def _sweep_revisions(limit: int) -> _Swept:
    now = datetime.now(timezone.utc)
    waiting_since = func.coalesce(InterviewAttempt.scoring_queued_at, InterviewAttempt.created_at)
    with SessionLocal.begin() as db:
        attempts = db.scalars(
            select(InterviewAttempt)
            .where(
                InterviewAttempt.evaluation_status == "pending",
                lease_is_free(InterviewAttempt.scoring_claimed_at, now, SCORING_LEASE),
                waiting_since <= now - LOST_AFTER,
            )
            .order_by(waiting_since)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        again, given_up = _requeue_or_fail(attempts, now)
        return _Swept(
            [partial(scoring_queue.add_attempt_task, attempt.id) for attempt in again],
            [{"kind": "revision", "attempt_id": attempt.id} for attempt in given_up],
        )


def _requeue_or_fail(
    rows: Sequence[InterviewTurn] | Sequence[InterviewAttempt], now: datetime
) -> tuple[list, list]:
    again, given_up = [], []
    for row in rows:
        if row.scoring_requeues >= MAX_REQUEUES:
            row.evaluation_status = "failed"
            row.scoring_claimed_at = None
            given_up.append(row)
        else:
            row.scoring_requeues += 1
            row.scoring_queued_at = now
            again.append(row)
    return again, given_up


def _sweep_reports(limit: int) -> _Swept:
    """Jobs with an answer still waiting are left alone: its score queues the report."""
    now = datetime.now(timezone.utc)
    waiting_since = func.coalesce(ReportJob.queued_at, ReportJob.updated_at)
    with SessionLocal.begin() as db:
        found = db.scalars(
            select(ReportJob)
            .where(
                ReportJob.status == "pending",
                ~exists().where(InterviewTurn.session_id == ReportJob.session_id, *_WAITING),
                lease_is_free(ReportJob.claimed_at, now, REPORT_LEASE),
                waiting_since <= now - LOST_AFTER,
            )
            .order_by(waiting_since)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        tasks, given_up = [], []
        for job in found:
            job.updated_at = now
            if job.requeues >= MAX_REQUEUES:
                job.status = "failed"
                job.error_code = "gave_up"
                job.claimed_at = None
                given_up.append({"kind": "report", "session_id": job.session_id})
            else:
                job.requeues += 1
                job.queued_at = now
                tasks.append(partial(scoring_queue.add_report_task, job.session_id))
        return _Swept(tasks, given_up)
