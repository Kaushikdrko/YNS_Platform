from app.core.assistants.quotes import (
    checked_quote,
    log_removed_quotes,
    log_unmatched_prose_quotes,
)
from app.core.prompts.reporter_prompt import (
    REPORTER_PROMPT_VERSION,
    REPORTER_SYSTEM,
    build_reporter_prompt,
    question_number,
)
from app.core.schemas.report import NewSessionReport, SessionReport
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
        response_model=NewSessionReport,
        task="write_report",
        prompt_version=REPORTER_PROMPT_VERSION,
    )

    answers = {
        question_number(turn, position): turn["answer_text"]
        for position, turn in enumerate(turn_evaluations, start=1)
    }
    report = NewSessionReport(**raw).model_dump()
    removed = 0
    for point in report["strengths"] + report["growth_areas"]:
        answer = answers.get(point["question_id"])
        if answer is None:
            point["question_id"] = None
        quote = checked_quote(point["quote"], answer or "")
        if quote is None and (point["quote"] or "").strip():
            removed += 1
        point["quote"] = quote
    log_removed_quotes("write_report", removed)
    prose = [
        *(point["text"] for point in report["strengths"] + report["growth_areas"]),
        *(category["notes"] for category in report["category_breakdown"]),
        *report["recommended_next_steps"],
    ]
    log_unmatched_prose_quotes("write_report", prose, list(answers.values()))

    return SessionReport(**report)
