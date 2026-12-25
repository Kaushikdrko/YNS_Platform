from typing import Any

from fastapi import HTTPException

from app.api.sessions.errors import api_error
from app.api.sessions.scoring import score_remaining_turns, wait_for_queued_scores
from app.core.assistants.reporter import generate_report
from app.services.ai_errors import AIOutputError
from app.services.profile_store import build_student_profile, get_student_profile
from app.services.session_store import (
    get_report_for_session,
    get_turns_for_session,
    write_report,
)


def create_report(session: dict[str, Any]) -> dict[str, Any]:
    """Return the session's report, writing it first if there isn't one.

    Two requests at once may both pay for a report. The first one saved is kept
    and both get it back.
    """
    session_id = session["id"]
    saved = get_report_for_session(session_id)
    if saved is not None:
        return saved

    # Until then the answers can still change.
    if session["status"] != "completed":
        raise api_error(
            409, "session_not_finished", "Finish the interview before generating a report."
        )
    if not _answered(get_turns_for_session(session_id)):
        raise api_error(
            400, "no_answers", "Answer at least one question before generating a report."
        )

    raw_profile = get_student_profile(session["user_id"])
    if raw_profile is None:
        raise HTTPException(status_code=404, detail="Profile not found — complete onboarding first")
    profile = build_student_profile(raw_profile)

    wait_for_queued_scores(session_id)
    score_remaining_turns(session)
    turns = _answered(get_turns_for_session(session_id))
    unscored = [turn["turn_index"] for turn in turns if turn["evaluation"] is None]
    if len(unscored) == len(turns):
        raise api_error(
            502,
            "scoring_failed",
            "We couldn't score your answers right now. They are saved, so please try again.",
        )

    try:
        report = generate_report(session, turns, profile)
    except ValueError:
        # Its message can quote the student.
        raise AIOutputError() from None

    return write_report({"session_id": session_id, **report.model_dump(), "unscored_turns": unscored})


def _answered(turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [turn for turn in turns if turn["answer_text"].strip()]
