"""``python -m demo.record``: saves one interview's feedback from the real AI, for the demo.

This is the only part of the demo that costs money, and it runs once, on the owner's machine,
with their Google sign-in. Without ``--record`` it only says what it would do. The questions
and answers are made up. The app's own evaluator and reporter write the feedback, and the
result goes to ``recorded_interview.json``, which the seed reads.
"""

import argparse
import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

from app.config import settings
from app.core.assistants.evaluator import evaluate_turn
from app.core.assistants.reporter import generate_report
from app.core.prompts.evaluator_prompt import evaluator_prompt_version
from app.core.prompts.reporter_prompt import REPORTER_PROMPT_VERSION
from app.core.schemas.session import FollowUp, PlannedQuestion, SessionPlan
from app.core.schemas.student import PassionProfile, StudentProfile
from scripts.ai_baseline import attempt_cost

PROJECT = "yns-interview-staging"
OUTPUT = Path(__file__).with_name("recorded_interview.json")

PROFILE = StudentProfile(
    student_id="demo-recording", career_stage="college_student", target_role="Public health",
    target_level="internship", major="Sociology", interests=["Spanish", "Spreadsheets"],
    passion_profile=PassionProfile(
        problem_to_solve="Families in my town miss out on benefits because the forms are confusing."
    ),
)


def _question(number: int, category: str, difficulty: str, text: str, intent: str, *skills: str) -> PlannedQuestion:
    return PlannedQuestion(
        id=f"q{number}", category=category, difficulty=difficulty, text=text, intent=intent,
        rubric_focus=list(skills),
    )


# Mixed on purpose: concrete, thin, helped by a follow-up, and honest about a mistake.
TURNS: list[tuple[PlannedQuestion, str, FollowUp | None]] = [
    (
        _question(1, "values", "warmup", "What is something you have spent time on lately that you cared about?",
                  "Start from something real", "specificity", "alignment_to_passion"),
        "I run a help table at our library on Saturdays. Last week a grandmother brought a letter she had been "
        "scared to open for a month. We read it together and it only asked for one pay stub.",
        None,
    ),
    (
        _question(2, "values", "core", "What problem do you want to solve, and who has it?",
                  "Name the problem and the people", "alignment_to_passion", "specificity"),
        "I want to help people in my community get the support they need, because everyone deserves a fair chance.",
        FollowUp(
            kind="probe", question="Who is one person you've seen run into this?",
            reply_text="My neighbor. She lost food benefits for six months because she left one box blank, and "
                       "nobody told her which box it was.",
        ),
    ),
    (
        _question(3, "behavioral", "core", "Tell me about a time something you tried did not work. What did you change?",
                  "Learn from a setback", "self_awareness", "problem_solving"),
        "I made a forty-line checklist and I was proud of it. Then I watched two parents give up on the first page. "
        "I had written it to show that I knew the rules, not to help them. I cut it to twelve lines and asked a "
        "parent to test each version.",
        None,
    ),
    (
        _question(4, "behavioral", "core", "Tell me about a disagreement in a team. How did it end?",
                  "Work with others", "self_awareness", "ownership"),
        "We had different opinions about how to run the table, but we talked about it and worked it out as a team.",
        None,
    ),
    (
        _question(5, "values", "stretch", "Five years from now, what would you like to be different because of your work?",
                  "Connect purpose to action", "alignment_to_passion", "ownership"),
        "I'd like a family to finish a benefits form in one visit. I don't know yet if that means working at the "
        "county or building better forms. This summer I want to sit with a caseworker and see where forms get stuck.",
        None,
    ),
]


class Attempts(logging.Handler):
    """Collects the token counts that the AI client logs, retries included."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[dict[str, Any]] = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.getMessage() == "ai_attempt":
            self.rows.append(record.data)


def record() -> dict[str, Any]:
    plan = SessionPlan(session_type="behavioral", questions=[question for question, _, _ in TURNS])
    turns = []
    for index, (question, answer, follow_up) in enumerate(TURNS):
        turns.append({
            "turn_index": index,
            "question": question.model_dump(),
            "answer_text": answer,
            "follow_up": follow_up.model_dump() if follow_up else None,
            "evaluation": evaluate_turn(question, answer, PROFILE, follow_up=follow_up).model_dump(),
            "prompt_version": evaluator_prompt_version(follow_up),
        })
    report = generate_report({"session_plan": plan.model_dump()}, turns, PROFILE)
    return {
        "recorded_on": date.today().isoformat(),
        "model": settings.gemini_model,
        "report_prompt_version": REPORTER_PROMPT_VERSION,
        "session_plan": plan.model_dump(),
        "turns": turns,
        "report": report.model_dump(),
    }


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Record real AI feedback for the demo. Costs money.")
    parser.add_argument("--record", action="store_true", help="make the paid calls")
    options = parser.parse_args(arguments)

    if settings.demo_mode or settings.gcp_project_id != PROJECT:
        raise SystemExit(f"This needs GCP_PROJECT_ID={PROJECT}, and DEMO_MODE off.")
    if OUTPUT.exists():
        raise SystemExit(f"{OUTPUT.name} is there already. Delete it first to pay for a new one.")
    print(f"{len(TURNS)} answers and 1 report: {len(TURNS) + 1} calls to {settings.gemini_model} in {PROJECT}.")
    if not options.record:
        print("Nothing was sent. Add --record to make the calls.")
        return

    attempts = Attempts()
    logger = logging.getLogger("app.services.gemini_client")
    logger.addHandler(attempts)
    logger.setLevel(logging.INFO)
    try:
        result = record()
        OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
        print(f"Saved {OUTPUT.name}.")
    finally:
        # Also after a failure, because earlier calls were still billed.
        costs = [attempt_cost(row, settings.gcp_location) for row in attempts.rows]
        known = sum(cost for cost in costs if cost is not None)
        unknown = sum(row.get("input_tokens") is None for row in attempts.rows)
        print(f"{len(costs)} attempts, about ${known:.4f}."
              + (f" {unknown} reported no tokens and may cost more." if unknown else "")
              + (" No price is known for this model." if None in costs else ""))


if __name__ == "__main__":
    main()
