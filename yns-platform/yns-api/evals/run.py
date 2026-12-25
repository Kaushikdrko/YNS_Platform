"""Score one set of answers several times and save the raw evaluations.

    python -m evals.run tuning            # prints calls and cost, spends nothing
    python -m evals.run tuning --spend    # calls Gemini
"""

import argparse
import hashlib
import json
import logging
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.core.prompts.evaluator_prompt import (
    EVALUATOR_PROMPT_VERSION,
    EVALUATOR_SYSTEM,
    build_evaluator_prompt,
)
from app.core.schemas.session import PlannedQuestion
from app.core.schemas.student import StudentProfile
from evals import common, eval_settings, rules
from evals.errors import Refused

STAGES = {"high_school": "high_school", "college": "college_student", "recent_grad": "recent_graduate"}
TOKEN_FIELDS = ("input_tokens", "cached_tokens", "output_tokens", "thought_tokens")
# A run that keeps failing (no credentials, no network) stops early.
MAX_FAILURES_IN_A_ROW = 3


def check_sheet(sheet: Path, answers: frozenset[str] | None = None) -> None:
    """No AI score is made or shown before the owner has scored everything."""
    missing = common.missing_scores(sheet, answers)
    if missing:
        raise Refused(
            f"{missing} scores in {sheet.name} are not filled in. No AI scores are made or "
            "shown until all are, so the owner stays blind."
        )


def check_allowed(set_name: str, sheet: Path | None = None) -> None:
    """Keep the owner blind, and keep the style limit ahead of the style results."""
    if set_name == "style":
        limit = eval_settings.STYLE_LIMIT
        if not isinstance(limit, (int, float)) or limit <= 0:
            raise Refused("Style pairs need an agreed limit: set STYLE_LIMIT in evals/eval_settings.py.")
    check_sheet(sheet or common.SHEET)


def to_inputs(item: dict) -> tuple[PlannedQuestion, str, StudentProfile]:
    question = PlannedQuestion(
        id=item["id"],
        category=item["category"],
        difficulty="core",
        text=item["question"],
        intent="",
        rubric_focus=item["skills"],
    )
    profile = StudentProfile(student_id="eval", career_stage=STAGES[item["stage"]])
    return question, item["answer"], profile


def _prompt(item: dict) -> str:
    question, answer, profile = to_inputs(item)
    return build_evaluator_prompt(
        question_text=question.text,
        question_category=question.category,
        skills=question.rubric_focus,
        score_all=True,
        answer_text=answer,
        profile=profile,
    )


def fingerprint(items: list[dict]) -> str:
    """Changes when the prompt text changes, even if its version number wasn't raised."""
    text = EVALUATOR_SYSTEM + "".join(_prompt(item) for item in items)
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def estimate(items: list[dict], repeats: int, price: tuple[float, float] | None) -> dict:
    """A rough figure: four characters to a token, and a fixed output size."""
    input_tokens = repeats * sum((len(EVALUATOR_SYSTEM) + len(_prompt(item))) // 4 for item in items)
    calls = repeats * len(items)
    output_tokens = calls * eval_settings.ESTIMATED_OUTPUT_TOKENS
    return {
        "calls": calls,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost": cost(input_tokens, output_tokens, price),
    }


def cost(input_tokens: int, output_tokens: int, price: tuple[float, float] | None) -> float | None:
    if price is None:
        return None
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.attempts: list[dict] = []
        self.quotes_removed = 0

    def emit(self, record: logging.LogRecord) -> None:
        if record.getMessage() == "ai_attempt":
            self.attempts.append(dict(record.data))
        elif record.getMessage() == "quotes_removed":
            self.quotes_removed += record.data["count"]


@contextmanager
def captured_logs():
    """Collect the app's own per-attempt and removed-quote logs."""
    handler = _Capture()
    loggers = [logging.getLogger(n) for n in ("app.services.gemini_client", "app.core.assistants.quotes")]
    levels = [logger.level for logger in loggers]
    for logger in loggers:
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    try:
        yield handler
    finally:
        for logger, level in zip(loggers, levels):
            logger.removeHandler(handler)
            logger.setLevel(level)


def score(
    set_name: str, items: list[dict], repeats: int, evaluator, path: Path, model: str, rule: dict | None = None
) -> dict:
    """Call ``evaluator`` for every item ``repeats`` times, saving after each call."""
    saved = {
        "set": set_name,
        "prompt_version": EVALUATOR_PROMPT_VERSION,
        "prompt_fingerprint": fingerprint(items),
        "model": model,
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repeats": repeats,
        "style_limit": eval_settings.STYLE_LIMIT,
        "min_regression_change": eval_settings.MIN_REGRESSION_CHANGE,
        "results": [],
    }
    if rule is not None:
        saved["rule"] = rule

    def save() -> None:
        path.write_text(json.dumps(saved, indent=1), encoding="utf-8")

    # Before the first call, so a folder that can't be written to costs nothing.
    save()
    failures = 0
    # Whole passes over the set, so a run that stops early still covers every item evenly.
    for repeat in range(1, repeats + 1):
        for item in items:
            record = {"id": item["id"], "repeat": repeat}
            start = time.monotonic()
            with captured_logs() as logs:
                try:
                    record["evaluation"] = evaluator(*to_inputs(item)).model_dump(mode="json")
                    failures = 0
                except Exception as error:
                    # The type only: messages can carry prompt or account details.
                    record["error"] = type(error).__name__
                    failures += 1
            # The whole call, with its retries and waits.
            record["latency_ms"] = round((time.monotonic() - start) * 1000)
            record["quotes_removed"] = logs.quotes_removed
            record["attempts"] = len(logs.attempts)
            for field in TOKEN_FIELDS:
                record[field] = sum(attempt.get(field) or 0 for attempt in logs.attempts)
            # A timed out attempt reports no tokens, so the sums above are short.
            record["usage_missing"] = sum(
                attempt.get("input_tokens") is None or attempt.get("output_tokens") is None
                for attempt in logs.attempts
            )
            if logs.attempts:
                saved["model"] = logs.attempts[-1]["model"]
            saved["results"].append(record)
            save()
            if failures >= MAX_FAILURES_IN_A_ROW:
                return saved
    return saved


def prepare_folder(folder: Path) -> None:
    """Make the folder, and have git ignore it if it is ours or new."""
    ours = folder.resolve() == common.RESULTS or not folder.exists()
    folder.mkdir(parents=True, exist_ok=True)
    if ours:
        (folder / ".gitignore").write_text("*\n", encoding="utf-8")


def main(argv: list[str] | None = None, evaluator=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.run", description=__doc__.split("\n")[0])
    parser.add_argument("set", choices=common.SETS)
    parser.add_argument("--repeats", type=int, default=3, help="times to score each answer (default 3)")
    parser.add_argument("--spend", action="store_true", help="really call Gemini, which costs money")
    parser.add_argument("--out", type=Path, default=common.RESULTS, help="folder for the saved JSON")
    parser.add_argument("--price", type=float, nargs=2, metavar=("INPUT", "OUTPUT"), help="dollars per million tokens")
    parser.add_argument("--rule", type=Path, help="decision rule to save with this run, for evals.compare")
    args = parser.parse_args(argv)
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")

    from app.config import settings

    items = common.load_items(args.set)
    price = tuple(args.price) if args.price else eval_settings.PRICES.get(settings.gemini_model)
    plan = estimate(items, args.repeats, price)
    money = "unknown (no price for this model; use --price)" if plan["cost"] is None else f"about ${plan['cost']:.2f}"
    print(f"Set {args.set}: {len(items)} answers x {args.repeats} = {plan['calls']} calls to {settings.gemini_model}")
    print(f"Estimated tokens: {plan['input_tokens']} input, {plan['output_tokens']} output and thinking")
    print(f"Estimated cost: {money}. Retries can raise it, up to three attempts a call.")

    try:
        rule = rules.load_rule(args.rule) if args.rule else None
        check_allowed(args.set)
    except Refused as refusal:
        print(f"Refused: {refusal}", file=sys.stderr)
        return 2
    if not args.spend:
        print("Nothing was run. Add --spend to call Gemini.")
        return 0
    if price is None:
        print("Refused: give --price so the cost is known before spending.", file=sys.stderr)
        return 2

    if evaluator is None:
        from app.core.assistants.evaluator import evaluate_turn as evaluator

    prepare_folder(args.out)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    path = args.out / f"{args.set}-v{EVALUATOR_PROMPT_VERSION}-{stamp}.json"
    saved = score(args.set, items, args.repeats, evaluator, path, settings.gemini_model, rule)

    results = saved["results"]
    failed = sum("error" in record for record in results)
    used_input = sum(record["input_tokens"] for record in results)
    used_output = sum(record["output_tokens"] + record["thought_tokens"] for record in results)
    print(f"Saved {len(results)} of {plan['calls']} calls to {path} ({failed} failed)")
    print(f"Reported tokens: {used_input} input, {used_output} output and thinking; about ${cost(used_input, used_output, price):.2f}")
    print("Attempts that timed out report no tokens but may still be billed.")
    return 1 if failed or len(results) < plan["calls"] else 0


if __name__ == "__main__":
    logging.lastResort = None  # Attempt warnings are saved with the results.
    sys.exit(main())
