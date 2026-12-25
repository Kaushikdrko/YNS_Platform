"""Locking the two scorers' finished sheets. No AI calls.

Scorers are "owner" and "second"; no names are kept. A lock is a hash of the
sheet, so any later edit is seen, and a lock is never replaced by a command.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from evals import common, eval_settings
from evals.errors import Refused

SCORERS = ("owner", "second")


def sheet_path(scorer: str) -> Path:
    return {"owner": common.SHEET, "second": common.OTHER_SCORER_SHEET}[scorer]


def finished_answers(path: Path) -> set[str]:
    """The answers scored. Each must be fully scored or left fully blank."""
    if not path.exists():
        raise Refused(f"{path.name} does not exist.")
    skills = common.answer_skills()
    scored = set()
    for answer_id, found in common.parse_sheet(path).items():
        if all(not value.strip("_") for value in found.values()):
            continue
        if sorted(found) != sorted(skills[answer_id]) or any(
            value not in ("1", "2", "3", "4", "5") for value in found.values()
        ):
            # The id only: this message must not show a score.
            raise Refused(f"{path.name}: {answer_id} is not fully scored with whole numbers 1 to 5.")
        scored.add(answer_id)
    if not scored:
        raise Refused(f"{path.name} has no scores.")
    return scored


def check_planned(path: Path, scored: set[str]) -> None:
    """The second scorer leaves answers blank, so count them against the plan."""
    for split, planned in eval_settings.SECOND_SCORER_ANSWERS.items():
        found = len(scored & common.split_ids(split))
        if found < planned:
            raise Refused(f"{path.name}: {found} of the {planned} planned {split} answers are scored.")


def read_locks() -> dict:
    return json.loads(common.LOCKS.read_text(encoding="utf-8")) if common.LOCKS.exists() else {}


def _write_locks(locks: dict) -> None:
    common.LOCKS.write_text(json.dumps(locks, indent=1) + "\n", encoding="utf-8")


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def lock(scorer: str) -> dict:
    path = sheet_path(scorer)
    scored = finished_answers(path)
    if scorer == "second":
        check_planned(path, scored)
    if scorer == "owner" and (missing := common.missing_scores(path)):
        raise Refused(f"The owner scores every answer; {missing} scores are not filled in.")
    locks = read_locks()
    if scorer in locks:
        if locks[scorer]["sha256"] != _hash(path):
            raise Refused(f"The {scorer} sheet was already locked and has changed since. Keep the original scores.")
        return locks[scorer]
    locks[scorer] = {"sha256": _hash(path), "answers": len(scored), "locked": _now()}
    _write_locks(locks)
    return locks[scorer]


def locked_scores() -> dict[str, dict]:
    """Each scorer's scores, only if both sheets are locked and unchanged."""
    locks = read_locks()
    for scorer in SCORERS:
        if scorer not in locks:
            raise Refused(f"The {scorer} sheet is not locked. Both must be before any comparison.")
        path = sheet_path(scorer)
        if not path.exists() or _hash(path) != locks[scorer]["sha256"]:
            raise Refused(f"The {scorer} sheet has changed since it was locked.")
    return {scorer: common.read_sheet(sheet_path(scorer)) for scorer in SCORERS}


def record_agreement(figures: dict) -> None:
    """Note that the people's agreement was reported, for these two sheets."""
    locks = read_locks()
    locks.setdefault(
        "agreement",
        {"sheets": [locks[scorer]["sha256"] for scorer in SCORERS], "reported": _now(), **figures},
    )
    _write_locks(locks)


def require_agreement() -> None:
    locks = read_locks()
    hashes = [locks.get(scorer, {}).get("sha256") for scorer in SCORERS]
    if locks.get("agreement", {}).get("sheets") != hashes:
        raise Refused("Report the two people's agreement first: python -m evals.people agreement.")
