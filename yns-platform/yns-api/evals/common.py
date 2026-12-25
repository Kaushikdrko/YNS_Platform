"""Reading the evaluation data and the owner's scoring sheets. No AI calls.

``data/design.json`` holds the intended quality of each answer and is never
read here.
"""

import json
import re
from pathlib import Path

EVALS = Path(__file__).resolve().parent
DATA = EVALS / "data"
SHEET = EVALS / "scoring-sheet.md"
SECOND_SHEET = EVALS / "scoring-sheet-2.md"
RESULTS = EVALS / "results"
SETS = ("tuning", "holdout", "style")
VERSIONS = ("reference", "variant")


def _read(name: str):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def holdout_ids() -> set[str]:
    return set(_read("split")["holdout"])


def load_items(set_name: str) -> list[dict]:
    """What to score: one item per answer, or two per style pair."""
    if set_name == "style":
        return [
            {**pair, "id": f"{pair['id']}:{version}", "answer": pair[version]}
            for pair in _read("style_pairs")
            for version in VERSIONS
        ]
    wanted = set(_read("split")[set_name])
    return [answer for answer in _read("answers") if answer["id"] in wanted]


def answer_skills() -> dict[str, list[str]]:
    return {answer["id"]: answer["skills"] for answer in _read("answers")}


def read_sheet(path: Path) -> dict[tuple[str, str], int]:
    """The filled scores, keyed by (answer id, skill). Blank lines are left out."""
    scores = {}
    answer_id = None
    for line in path.read_text(encoding="utf-8").splitlines():
        heading = re.fullmatch(r"## (a\d+)\s*", line)
        if heading:
            answer_id = heading.group(1)
            continue
        score = re.fullmatch(r"- ([a-z_]+):\s*([1-5])\s*", line)
        if score and answer_id:
            scores[(answer_id, score.group(1))] = int(score.group(2))
    return scores


def missing_scores(path: Path) -> int:
    """How many of the 40 answers' skill scores are not filled in."""
    wanted = {(answer_id, skill) for answer_id, skills in answer_skills().items() for skill in skills}
    if not path.exists():
        return len(wanted)
    return len(wanted - set(read_sheet(path)))
