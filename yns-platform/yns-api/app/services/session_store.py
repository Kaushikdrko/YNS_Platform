import logging
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any, get_args
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import settings
from app.core.schemas.session import Skill
from app.database import SessionLocal
from app.models import InterviewSession, InterviewTurn, ReportJob, SessionReport

logger = logging.getLogger(__name__)

# The daily limit counts from midnight here. A fixed zone, because one sent by
# the browser could be changed to start a new day early.
DAILY_LIMIT_ZONE = ZoneInfo("America/Chicago")

# How long one worker keeps an answer or a revision to itself. The evaluator has 30
# seconds in total, which leaves time for the database work around it.
SCORING_LEASE = timedelta(seconds=60)

"""SQLAlchemy/Cloud SQL access for interview_sessions/interview_turns/
session_reports. Mirrors the call signatures the old supabase_client.py
versions had (same dict-return shape), so sessions/router.py and
reports/router.py only needed an import swap. These tables now live on
Cloud SQL alongside app_users — see docs/migration.md.

The rules for changing an answer or a session's status are in
app/api/sessions/answers.py.
"""


def _session_to_dict(session: InterviewSession) -> dict[str, Any]:
    return {
        "id": session.id,
        "user_id": session.user_id,
        "session_type": session.session_type,
        "status": session.status,
        "session_plan": session.session_plan,
        "started_at": session.started_at,
        "completed_at": session.completed_at,
        "created_at": session.created_at,
        "creation_hash": session.creation_hash,
    }


def turn_to_dict(turn: InterviewTurn) -> dict[str, Any]:
    # At most one is asked for each question.
    follow_up = turn.follow_ups[-1] if turn.follow_ups else None
    return {
        "id": turn.id,
        "session_id": turn.session_id,
        "turn_index": turn.turn_index,
        "question": turn.question,
        "answer_text": turn.answer_text or "",
        "answer_version": turn.answer_version,
        "evaluation_status": turn.evaluation_status,
        "evaluation": turn.evaluation,
        "follow_up": {
            "kind": follow_up.kind,
            "question": follow_up.question,
            "reply_text": follow_up.reply_text,
        }
        if follow_up
        else None,
        "created_at": turn.created_at,
    }


def _report_to_dict(report: SessionReport) -> dict[str, Any]:
    return {
        "session_id": report.session_id,
        "overall": report.overall,
        "category_breakdown": report.category_breakdown,
        "strengths": report.strengths,
        "growth_areas": report.growth_areas,
        "recommended_next_steps": report.recommended_next_steps,
        "unscored_turns": report.unscored_turns,
        "generated_at": report.generated_at,
    }


def _session_with_key(db: Session, user_id: str, creation_key: str) -> InterviewSession | None:
    return db.scalar(
        select(InterviewSession).where(
            InterviewSession.user_id == user_id,
            InterviewSession.creation_key == creation_key,
        )
    )


def get_session_by_creation_key(user_id: str, creation_key: str) -> dict[str, Any] | None:
    with SessionLocal() as db:
        session = _session_with_key(db, user_id, creation_key)
        return _session_to_dict(session) if session is not None else None


def _reached_daily_limit(db: Session, user_id: str) -> bool:
    """Whether the student has started as many interviews today as allowed.

    Every saved session counts, including abandoned ones.
    """
    today = datetime.now(DAILY_LIMIT_ZONE).date()
    midnight = datetime.combine(today, datetime.min.time(), DAILY_LIMIT_ZONE).astimezone(timezone.utc)
    started = db.scalar(
        select(func.count())
        .select_from(InterviewSession)
        .where(InterviewSession.user_id == user_id, InterviewSession.created_at >= midnight)
    )
    return started >= settings.daily_session_limit


def reached_daily_limit(user_id: str) -> bool:
    with SessionLocal() as db:
        return _reached_daily_limit(db, user_id)


def write_session(session_data: dict[str, Any]) -> dict[str, Any] | None:
    """Save a new session, or return the one already saved under the same creation key.

    Returns None, saving nothing, if the student is at the daily limit.
    """
    user_id = session_data["user_id"]
    creation_key = session_data.get("creation_key")

    with SessionLocal() as db:
        # A student's saves take turns until commit, so two can't both take the last place.
        db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"daily_sessions:{user_id}"))))
        if creation_key:
            existing = _session_with_key(db, user_id, creation_key)
            if existing is not None:
                return _session_to_dict(existing)
        if _reached_daily_limit(db, user_id):
            return None

        now = datetime.now(timezone.utc)
        session = InterviewSession(
            user_id=user_id,
            session_type=session_data["session_type"],
            status=session_data["status"],
            session_plan=session_data["session_plan"],
            creation_key=creation_key,
            creation_hash=session_data.get("creation_hash"),
            started_at=now,
            created_at=now,
        )
        db.add(session)
        db.commit()
        return _session_to_dict(session)


def get_unfinished_session(user_id: str) -> dict[str, Any] | None:
    """The student's newest session that is still in progress."""
    with SessionLocal() as db:
        session = db.scalar(
            select(InterviewSession)
            .where(InterviewSession.user_id == user_id, InterviewSession.status == "in_progress")
            .order_by(InterviewSession.created_at.desc())
            .limit(1)
        )
        return _session_to_dict(session) if session is not None else None


def get_turn(session_id: str, turn_index: int) -> dict[str, Any] | None:
    with SessionLocal() as db:
        turn = db.scalar(
            select(InterviewTurn).where(
                InterviewTurn.session_id == session_id, InterviewTurn.turn_index == turn_index
            )
        )
        return turn_to_dict(turn) if turn is not None else None


def lease_is_free(
    claimed_at: ColumnElement[datetime | None], now: datetime, lease: timedelta
) -> ColumnElement[bool]:
    return or_(claimed_at.is_(None), claimed_at <= now - lease)


def claim_answer(turn: dict[str, Any]) -> datetime | None:
    """Keep other workers off a ``pending`` answer while this one scores it.

    Returns the claim, which saving the score needs, or None if another worker holds
    the answer or it has changed since ``turn`` was read.
    """
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as db:
        previous = db.scalar(
            select(InterviewTurn.scoring_claimed_at).where(InterviewTurn.id == turn["id"])
        )
        claimed = db.scalar(
            update(InterviewTurn)
            .where(
                InterviewTurn.id == turn["id"],
                InterviewTurn.answer_version == turn["answer_version"],
                InterviewTurn.evaluation_status == "pending",
                lease_is_free(InterviewTurn.scoring_claimed_at, now, SCORING_LEASE),
            )
            .values(scoring_claimed_at=now)
            .execution_options(synchronize_session=False)
            .returning(InterviewTurn.id)
        )
    if claimed is None:
        return None
    if previous is not None:
        log_repeated_work("answer", session_id=turn["session_id"], turn_index=turn["turn_index"])
    return now


def log_repeated_work(kind: str, **ids: Any) -> None:
    """A worker held this work and never finished it, so Gemini may be paid for it twice."""
    logger.warning("lease_replaced", extra={"data": {"kind": kind, **ids}})


def release_answer(turn_id: str, claimed_at: datetime) -> None:
    """Give up a claim, so a retry need not wait for it to run out."""
    with SessionLocal.begin() as db:
        _release_answer(db, turn_id, claimed_at)


def _release_answer(db: Session, turn_id: str, claimed_at: datetime) -> None:
    db.execute(
        update(InterviewTurn)
        .where(InterviewTurn.id == turn_id, InterviewTurn.scoring_claimed_at == claimed_at)
        .values(scoring_claimed_at=None)
        .execution_options(synchronize_session=False)
    )


def _lock_session(db: Session, session_id: str) -> None:
    """Always the first lock taken, and the answers' locks come after it."""
    db.execute(
        select(InterviewSession.id).where(InterviewSession.id == session_id).with_for_update()
    )


def save_score(
    turn: dict[str, Any],
    evaluation: dict[str, Any] | None,
    *,
    prompt_version: str,
    model: str,
    claimed_at: datetime | None = None,
) -> bool:
    """Record the result of scoring ``turn``, where None means that scoring failed.

    Saves nothing, and returns False, if the answer has changed since ``turn`` was
    read, if it is already scored, or if the session has a report, which this score
    would contradict. The worker passes its claim, and can save only while it holds it.
    """
    source = None
    if evaluation is not None:
        source = {
            "prompt_version": prompt_version,
            "model": model,
            "answer_version": turn["answer_version"],
        }
    if claimed_at is None:
        may_save = [InterviewTurn.evaluation_status.in_(["pending", "failed"])]
    else:
        may_save = [
            InterviewTurn.evaluation_status == "pending",
            InterviewTurn.scoring_claimed_at == claimed_at,
        ]
    with SessionLocal.begin() as db:
        # Two statements on purpose. As a subquery of the update, the check for a report
        # would not run again after waiting for a lock, and could miss a new report.
        _lock_session(db, turn["session_id"])
        saved = None
        if db.get(SessionReport, turn["session_id"]) is None:
            saved = db.scalar(
                update(InterviewTurn)
                .where(
                    InterviewTurn.id == turn["id"],
                    InterviewTurn.answer_version == turn["answer_version"],
                    *may_save,
                )
                .values(
                    evaluation=evaluation,
                    evaluation_status="failed" if evaluation is None else "scored",
                    evaluation_source=source,
                    scoring_claimed_at=None,
                )
                .execution_options(synchronize_session=False)
                .returning(InterviewTurn.id)
            )
        if saved is None and claimed_at is not None:
            _release_answer(db, turn["id"], claimed_at)
        return saved is not None


def get_sessions_for_user(user_id: str, limit: int | None = None) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        query = (
            db.query(InterviewSession)
            .filter(InterviewSession.user_id == user_id, InterviewSession.status == "completed")
            .order_by(InterviewSession.created_at.desc())
        )
        if limit is not None:
            query = query.limit(limit)
        return [_session_to_dict(s) for s in query.all()]


def browser_time_zone(name: str | None) -> tzinfo:
    """The time zone the browser named, or UTC if it sent none we know."""
    if not name:
        return timezone.utc
    if len(name) <= 64:
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            pass
    # The value is left out: a request can put anything in it.
    logger.warning("time_zone_rejected")
    return timezone.utc


def _local_date(value: Any, zone: tzinfo) -> date | None:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(zone).date()


def _score_as_percent(value: Any) -> float | None:
    if not isinstance(value, (int, float)):
        return None
    if value <= 5:
        return (float(value) / 5) * 100
    return float(value)


def _practice_streak_days(completed_sessions: list[dict[str, Any]], zone: tzinfo) -> int:
    practiced_dates = {
        parsed
        for parsed in (_local_date(session.get("completed_at"), zone) for session in completed_sessions)
        if parsed is not None
    }
    if not practiced_dates:
        return 0

    today = datetime.now(zone).date()
    yesterday = today - timedelta(days=1)

    if today in practiced_dates:
        cursor = today
    elif yesterday in practiced_dates:
        cursor = yesterday
    else:
        return 0

    streak = 0
    while cursor in practiced_dates:
        streak += 1
        cursor -= timedelta(days=1)

    return streak


def current_week_bounds(zone: tzinfo) -> tuple[datetime, datetime]:
    today = datetime.now(zone).date()
    monday = today - timedelta(days=today.weekday())
    start = datetime.combine(monday, datetime.min.time(), zone)
    end = start + timedelta(days=7)
    return start, end


def get_dashboard_stats_for_user(user_id: str, time_zone: str | None = None) -> dict[str, Any]:
    with SessionLocal() as db:
        sessions = (
            db.query(InterviewSession).filter(InterviewSession.user_id == user_id).all()
        )
        completed_sessions = [_session_to_dict(s) for s in sessions if s.status == "completed"]
        session_ids = [s.id for s in sessions]

        turns: list[InterviewTurn] = []
        if session_ids:
            turns = (
                db.query(InterviewTurn).filter(InterviewTurn.session_id.in_(session_ids)).all()
            )

    answered_turns = [turn for turn in turns if (turn.answer_text or "").strip()]
    scores = [
        score
        for score in (
            _score_as_percent((turn.evaluation or {}).get("overall"))
            for turn in answered_turns
        )
        if score is not None
    ]

    return {
        "interviews_completed": len(completed_sessions),
        "questions_answered": len(answered_turns),
        "average_feedback_score": round(sum(scores) / len(scores)) if scores else None,
        "practice_streak_days": _practice_streak_days(completed_sessions, browser_time_zone(time_zone)),
    }


def get_weekly_progress_for_user(
    user_id: str, time_zone: str | None = None
) -> list[dict[str, Any]]:
    zone = browser_time_zone(time_zone)
    days = [
        {"day": "Mon", "questions": 0},
        {"day": "Tue", "questions": 0},
        {"day": "Wed", "questions": 0},
        {"day": "Thu", "questions": 0},
        {"day": "Fri", "questions": 0},
        {"day": "Sat", "questions": 0},
        {"day": "Sun", "questions": 0},
    ]

    with SessionLocal() as db:
        session_ids = [
            row[0]
            for row in db.query(InterviewSession.id)
            .filter(InterviewSession.user_id == user_id)
            .all()
        ]

        if not session_ids:
            return days

        week_start, week_end = current_week_bounds(zone)
        turns = (
            db.query(InterviewTurn.created_at, InterviewTurn.answer_text)
            .filter(
                InterviewTurn.session_id.in_(session_ids),
                InterviewTurn.created_at >= week_start,
                InterviewTurn.created_at < week_end,
            )
            .all()
        )

    for created_at, answer_text in turns:
        if not (answer_text or "").strip():
            continue
        created_date = _local_date(created_at, zone)
        if created_date is None:
            continue
        days[created_date.weekday()]["questions"] += 1

    return days


# The name a student sees, and what to do next time.
_SKILLS = {
    "specificity": ("Specificity", "name a real person, number, tool or moment."),
    "self_awareness": ("Self-awareness", "say why you did it and what you would change."),
    "technical_depth": ("Technical depth", "explain how it works and why you chose that way."),
    "ownership": ("Ownership", "say what you did yourself, using \u201cI\u201d."),
    "alignment_to_passion": (
        "Alignment to your purpose",
        "connect your story to the problem you want to solve.",
    ),
    "communication_clarity": (
        "Communication clarity",
        "lead with your main point, then give one example of it.",
    ),
    "problem_solving": ("Problem solving", "walk through your options and why you picked one."),
}
# Fewer scores than this say too little about a skill.
_MIN_SKILL_SCORES = 2


def _weakest_skill(turns: list[dict[str, Any]]) -> tuple[str, float, int] | None:
    """The skill with the lowest average score, that average and how many scores it has."""
    scores: dict[str, list[int]] = {}
    for turn in turns:
        if not (turn.get("answer_text") or "").strip():
            continue
        for dimension in (turn.get("evaluation") or {}).get("dimensions") or []:
            # Old evaluations may name skills that are no longer used.
            if dimension.get("name") in get_args(Skill):
                scores.setdefault(dimension["name"], []).append(dimension["score"])

    averages = [
        (sum(values) / len(values), -len(values), name)
        for name, values in scores.items()
        if len(values) >= _MIN_SKILL_SCORES
    ]
    if not averages:
        return None
    average, negative_count, name = min(averages)
    return name, average, -negative_count


def get_focus_area_for_user(user_id: str) -> dict[str, Any]:
    session_ids = [session["id"] for session in get_sessions_for_user(user_id, limit=12)]
    if not session_ids:
        return {
            "focus_area": None,
            "detail": "Complete an interview session to unlock a personalized focus area.",
            "supporting_category": None,
            "average_recent_score": None,
            "report_count": 0,
        }

    with SessionLocal() as db:
        report_count = (
            db.query(SessionReport).filter(SessionReport.session_id.in_(session_ids)).count()
        )

    weakest = _weakest_skill(get_turns_for_sessions(session_ids))
    if weakest is None:
        return {
            "focus_area": None,
            "detail": "Answer a few more questions to see which skill to work on next.",
            "supporting_category": None,
            "average_recent_score": None,
            "report_count": report_count,
        }

    name, average, count = weakest
    label, tip = _SKILLS[name]
    return {
        "focus_area": label,
        "detail": (
            f"Your lowest skill across recent answers, scored on {count} of them. "
            f"Next time, {tip}"
        ),
        "supporting_category": None,
        "average_recent_score": round(average, 1),
        "report_count": report_count,
    }


def get_session_with_plan(session_id: str) -> dict[str, Any] | None:
    with SessionLocal() as db:
        session = db.get(InterviewSession, session_id)
        return _session_to_dict(session) if session is not None else None


def get_turns_for_session(session_id: str) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        turns = (
            db.query(InterviewTurn)
            .filter(InterviewTurn.session_id == session_id)
            .order_by(InterviewTurn.turn_index.asc())
            .all()
        )
        return [turn_to_dict(t) for t in turns]


def get_turns_for_sessions(session_ids: list[str]) -> list[dict[str, Any]]:
    if not session_ids:
        return []

    with SessionLocal() as db:
        turns = (
            db.query(InterviewTurn)
            .filter(InterviewTurn.session_id.in_(session_ids))
            .order_by(InterviewTurn.turn_index.asc())
            .all()
        )
        return [turn_to_dict(t) for t in turns]


class ScoresChangedError(Exception):
    """The scores are no longer the ones the report was written from."""


def write_report(
    report_data: dict[str, Any], turns: list[dict[str, Any]], claimed_at: datetime | None = None
) -> dict[str, Any] | None:
    """Save a report unless the session already has one. Returns the saved report.

    ``turns`` is every turn of the session, as read before writing the report. Raises
    ScoresChangedError, saving nothing, if a score is different now. The worker passes
    its claim on the report job, and gets None if it no longer holds it.
    """
    session_id = report_data["session_id"]
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as db:
        # A score takes the session's lock too, so none can be saved from here on.
        _lock_session(db, session_id)
        if db.get(SessionReport, session_id) is None:
            saved_turns = db.scalars(
                select(InterviewTurn)
                .where(InterviewTurn.session_id == session_id)
                .with_for_update()
            )
            scores = {
                turn.id: (turn.answer_version, turn.evaluation_status, turn.evaluation)
                for turn in saved_turns
            }
            if scores != {
                turn["id"]: (turn["answer_version"], turn["evaluation_status"], turn["evaluation"])
                for turn in turns
            }:
                raise ScoresChangedError()
            if claimed_at is not None and not _holds_report_job(db, session_id, claimed_at):
                return None
            db.execute(
                insert(SessionReport)
                .values(**report_data, generated_at=now)
                .on_conflict_do_nothing(index_elements=[SessionReport.session_id])
            )
        # Direct mode has no job, unless the session was finished in queue mode.
        db.execute(
            update(ReportJob)
            .where(ReportJob.session_id == session_id)
            .values(status="ready", claimed_at=None, error_code=None, updated_at=now)
            .execution_options(synchronize_session=False)
        )
        return _report_to_dict(db.get_one(SessionReport, session_id))


def _holds_report_job(db: Session, session_id: str, claimed_at: datetime) -> bool:
    job = select(ReportJob.session_id).where(
        ReportJob.session_id == session_id,
        ReportJob.status == "pending",
        ReportJob.claimed_at == claimed_at,
    )
    return db.scalar(job.with_for_update()) is not None


def get_report_for_session(session_id: str) -> dict[str, Any] | None:
    with SessionLocal() as db:
        report = db.get(SessionReport, session_id)
        return _report_to_dict(report) if report is not None else None
