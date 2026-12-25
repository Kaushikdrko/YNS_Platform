"""The decision rule for comparing two options, written before the candidate runs."""

import json
import math
from pathlib import Path

from evals.errors import Refused

# Points closer to the owner needed, and the extra latency and cost accepted.
FIELDS = ("min_quality_gain", "max_extra_p95_ms", "max_extra_dollars_per_100")


def check_rule(rule: object) -> dict:
    if not isinstance(rule, dict) or sorted(rule) != sorted(FIELDS):
        raise Refused(f"A rule has exactly these fields: {', '.join(FIELDS)}.")
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in rule.values()):
        raise Refused("Every value in a rule is a number.")
    # JSON allows Infinity and NaN, which would switch a limit off.
    if not all(map(math.isfinite, rule.values())):
        raise Refused("Every value in a rule is finite.")
    if not rule["min_quality_gain"] > 0:
        raise Refused("min_quality_gain must be above 0.")
    return rule


def load_rule(path: Path) -> dict:
    try:
        rule = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise Refused(f"Can't read a rule from {path.name}.") from None
    return check_rule(rule)


def saved_rule(paths: list[Path]) -> dict:
    """The one rule that every candidate run saved before its first call."""
    found = [json.loads(path.read_text(encoding="utf-8")).get("rule") for path in paths]
    if None in found:
        raise Refused("Every candidate run needs a rule saved with it: evals.run ... --rule FILE.")
    if any(rule != found[0] for rule in found):
        raise Refused("The candidate runs saved different rules.")
    return check_rule(found[0])
