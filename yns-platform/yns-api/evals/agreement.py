"""Agreement between two sets of scores, with 95% intervals. Never "accuracy".

Scores are {(answer id, skill): {run: score}}; a person has one run.
"""

from collections import defaultdict
from statistics import fmean

from evals import metrics
from evals.tables import table

# Below this many answers, no figures are given.
MIN_ANSWERS = 10
TOO_FEW = "too few to say"
MEASURES = ("signed", "mad", "within_one", "kappa")


def as_runs(scores: dict) -> dict:
    """A person's sheet in the same shape as repeated AI runs."""
    return {key: {1: value} for key, value in scores.items()}


def _statistic(sample: list[tuple[int, int, int]]) -> dict:
    """Each run is compared on its own, and the figures averaged."""
    runs = defaultdict(list)
    for run, value, other in sample:
        runs[run].append((value, other))
    kappas = [k for k in map(metrics.weighted_kappa, runs.values()) if k is not None]
    return {
        "signed": fmean(fmean(a - b for a, b in pairs) for pairs in runs.values()),
        "mad": fmean(map(metrics.mean_absolute_difference, runs.values())),
        "within_one": fmean(map(metrics.share_within_one, runs.values())),
        "kappa": fmean(kappas) if kappas else None,
    }


def measure(first: dict, second: dict, keys: set) -> dict:
    """``first`` against ``second`` on ``keys``. Differences are first minus second.

    Each figure is (value, low, high); low and high are None if there is no interval.
    """
    by_answer = defaultdict(list)
    for key in sorted(keys):
        by_answer[key[0]] += [(run, value, second[key][1]) for run, value in first[key].items()]
    found = {"answers": len(by_answer), "scores": len(keys), "figures": None}
    if len(by_answer) < MIN_ANSWERS:
        return found
    groups = list(by_answer.values())
    point = _statistic([value for group in groups for value in group])
    samples = metrics.resample(groups, _statistic)
    found["figures"] = {}
    for name in MEASURES:
        values = [sample[name] for sample in samples if sample[name] is not None]
        # Kappa is undefined when both sides give one score throughout.
        usable = point[name] is not None and len(values) >= 0.95 * len(samples)
        low, high = metrics.interval(values) if usable else (None, None)
        found["figures"][name] = (point[name], low, high)
    return found


def _cell(name: str, figure: tuple) -> str:
    value, low, high = figure
    if value is None:
        return "undefined"
    pattern = {"signed": "{:+.2f}", "within_one": "{:.0%}"}.get(name, "{:.2f}")
    spread = TOO_FEW if low is None else f"{pattern.format(low)} to {pattern.format(high)}"
    return f"{pattern.format(value)} ({spread})"


def comparison_table(comparisons: list[tuple[str, dict, dict]], keys: set) -> list[str]:
    """``comparisons`` are (label, first, second), all on the same ``keys``.

    One row overall and one per skill for each.
    """
    if not keys:
        return ["No scores in common.", ""]
    head = ["Comparison", "Skill", "n answers", "n scores", "Mean difference", "Mean abs. difference",
            "Within one", "Weighted kappa"]
    rows = []
    for skill in [None, *sorted({skill for _, skill in keys})]:
        chosen = {key for key in keys if skill is None or key[1] == skill}
        for label, first, second in comparisons:
            found = measure(first, second, chosen)
            cells = (
                [_cell(name, found["figures"][name]) for name in MEASURES]
                if found["figures"]
                else [TOO_FEW] * len(MEASURES)
            )
            rows.append([label, skill or "**all**", found["answers"], found["scores"], *cells])
    return [
        "Agreement, not accuracy. 95% intervals in brackets, from resampling whole answers.",
        f"Under {MIN_ANSWERS} answers no figures are given.",
        "",
        *table(head, rows),
    ]
