"""Does the interviewer ask a follow-up after vague answers, and not after complete ones?

    python -m evals.follow_ups.run            # says what it would do, spends nothing
    python -m evals.follow_ups.run --spend    # calls Gemini once for each answer

``answers.json`` holds 24 made-up answers with the step expected after each. The
target was set before the first run: at least 10 of the 12 vague answers get a
follow-up, and at most 2 of the 12 complete ones do. This is separate from the
scoring checks in ``evals/``. Don't copy these answers into the interviewer's prompt.
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Callable

from app.core.assistants.interviewer import InterviewerResponse, get_interviewer_response
from app.core.interview_controller import InterviewState, next_step
from app.core.prompts.interviewer_prompt import INTERVIEWER_PROMPT_VERSION

ANSWERS = Path(__file__).resolve().parent / "answers.json"
MIN_VAGUE_ASKED = 10
MAX_COMPLETE_ASKED = 2


def load_answers() -> list[dict]:
    return json.loads(ANSWERS.read_text(encoding="utf-8"))


def step_for(item: dict, interviewer: Callable[..., InterviewerResponse]) -> tuple[str, str]:
    """The step a student would see after this answer, and what is said."""
    suggestion = interviewer(item["question"], item["answer"], [], item["next_question"])
    # As if it were the first question of an interview, so no limit applies.
    state = InterviewState(
        in_progress=True,
        answer_text=item["answer"],
        answer_version=1,
        already_scored=False,
        has_later_turn=False,
        is_last_question=False,
        follow_ups_on_question=0,
        follow_ups_in_session=0,
    )
    step = next_step(state, suggestion)
    if step.follow_up:
        return step.follow_up.kind, step.follow_up.question
    return "move_on", step.transition or ""


def main(argv: list[str] | None = None, interviewer=get_interviewer_response) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m evals.follow_ups.run", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--spend", action="store_true", help="really call Gemini, which costs money")
    args = parser.parse_args(argv)

    items = load_answers()
    if not args.spend:
        print(f"This would make {len(items)} short Gemini calls. Add --spend to run it.")
        return 0

    asked = {"vague": 0, "complete": 0}
    failed = 0
    for item in items:
        group = "complete" if item["expected"] == "move_on" else "vague"
        try:
            step, said = step_for(item, interviewer)
        except Exception as error:
            # The type only: messages can carry account details.
            print(f"{item['id']}  failed: {type(error).__name__}")
            failed += 1
            continue
        asked[group] += step != "move_on"
        print(f"{item['id']}  expected {item['expected']:<9} got {step:<9} {said}")

    groups = {
        "vague": sum(item["expected"] != "move_on" for item in items),
        "complete": sum(item["expected"] == "move_on" for item in items),
    }
    print(f"\nInterviewer prompt version {INTERVIEWER_PROMPT_VERSION}")
    print(f"Vague answers with a follow-up:    {asked['vague']} of {groups['vague']} (target: at least {MIN_VAGUE_ASKED})")
    print(f"Complete answers with a follow-up: {asked['complete']} of {groups['complete']} (target: at most {MAX_COMPLETE_ASKED})")
    if failed:
        # In an interview a failure moves on, which would flatter the second rate.
        print(f"{failed} calls failed, so this run is not judged.")
        return 1
    met = asked["vague"] >= MIN_VAGUE_ASKED and asked["complete"] <= MAX_COMPLETE_ASKED
    print("Target met." if met else "Target not met.")
    return 0 if met else 1


if __name__ == "__main__":
    logging.lastResort = None  # Failures are printed above.
    sys.exit(main())
