from app.core.prompts.reporter_prompt import (
    REPORTER_PROMPT_VERSION,
    REPORTER_SYSTEM,
    build_reporter_prompt,
)
from app.core.schemas.report import SessionReport
from app.core.schemas.student import StudentProfile
from app.services.gemini_client import call_gemini


def _flatten_turn(turn: dict) -> dict:
    question = turn.get("question", {}) or {}
    evaluation = turn.get("evaluation", {}) or {}

    return {
        "turn_index": turn.get("turn_index"),
        "category": question.get("category"),
        "difficulty": question.get("difficulty"),
        "question_text": question.get("text"),
        "overall": evaluation.get("overall"),
        "dimensions": evaluation.get("dimensions", []),
        "answer_text": turn.get("answer_text"),
        "notable_strengths": evaluation.get("notable_strengths", []),
        "notable_gaps": evaluation.get("notable_gaps", []),
    }


def generate_report(
    session: dict,
    all_turns: list[dict],
    student_profile: StudentProfile,
) -> SessionReport:
    session_plan = session.get("session_plan") or session
    turn_evaluations = [
        _flatten_turn(turn)
        for turn in all_turns
        if str(turn.get("answer_text") or "").strip()
        and isinstance(turn.get("evaluation"), dict)
    ]

    if not turn_evaluations:
        raise ValueError("Answer at least one question before generating a report.")

    prompt = build_reporter_prompt(
        profile=student_profile,
        session_plan=session_plan,
        turn_evaluations=turn_evaluations,
    )

    raw = call_gemini(
        contents=prompt,
        system=REPORTER_SYSTEM,
        response_model=SessionReport,
        task="write_report",
        prompt_version=REPORTER_PROMPT_VERSION,
    )

    return SessionReport(**raw)
