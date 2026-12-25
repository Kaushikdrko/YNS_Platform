"""Reading the evaluation data and the owner's scoring sheets. No AI calls.

``data/design.json`` holds the intended quality of each answer and is never
read here.
"""

import json
import re
from pathlib import Path

from evals.errors import Refused

EVALS = Path(__file__).resolve().parent
DATA = EVALS / "data"
SHEET = EVALS / "scoring-sheet.md"
# The owner's own second pass, for consistency. Not the second scorer.
SECOND_SHEET = EVALS / "scoring-sheet-2.md"
# The second scorer's sheet, and the record of both people's locked sheets.
OTHER_SCORER_SHEET = EVALS / "scoring-sheet-second.md"
LOCKS = EVALS / "sheet-locks.json"
RESULTS = EVALS / "results"
SETS = ("tuning", "holdout", "style")
VERSIONS = ("reference", "variant")
# The set the owner scored alone. Any answer beyond it needs both people.
ORIGINAL_ANSWERS = frozenset(f"a{i:02}" for i in range(1, 41))


def _read(name: str):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def split_ids(name: str) -> set[str]:
    return set(_read("split")[name])


def holdout_ids() -> set[str]:
    return split_ids("holdout")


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


def expanded() -> bool:
    return bool(set(answer_skills()) - ORIGINAL_ANSWERS)


def parse_sheet(path: Path) -> dict[str, dict[str, str]]:
    """{answer id: {skill: what is written}}. The one reading of a sheet.

    Unknown or repeated answers and rows are refused. Messages never show a score.
    """
    skills = answer_skills()
    found: dict[str, dict[str, str]] = {}
    answer_id = None
    for line in path.read_text(encoding="utf-8").splitlines():
        heading = re.fullmatch(r"## (a\d+)\s*", line)
        if heading:
            answer_id = heading.group(1)
            if answer_id not in skills or answer_id in found:
                raise Refused(f"{path.name} has an unknown or repeated answer: {answer_id}.")
            found[answer_id] = {}
            continue
        row = re.fullmatch(r"- ([a-z_]+):(.*)", line)
        if row and answer_id:
            skill = row.group(1)
            if skill not in skills[answer_id] or skill in found[answer_id]:
                raise Refused(f"{path.name}: {answer_id} has an unexpected or repeated row.")
            found[answer_id][skill] = row.group(2).strip()
    return found


def read_sheet(path: Path) -> dict[tuple[str, str], int]:
    """The filled scores, keyed by (answer id, skill). Blank lines are left out."""
    return {
        (answer_id, skill): int(value)
        for answer_id, rows in parse_sheet(path).items()
        for skill, value in rows.items()
        if value in ("1", "2", "3", "4", "5")
    }


def missing_scores(path: Path, answers: frozenset[str] | None = None) -> int:
    """How many skill scores are not filled in, for all the answers or those given."""
    wanted = {
        (answer_id, skill)
        for answer_id, skills in answer_skills().items()
        if answers is None or answer_id in answers
        for skill in skills
    }
    if not path.exists():
        return len(wanted)
    return len(wanted - set(read_sheet(path)))
