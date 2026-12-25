"""The report's numbers, in plain Python."""

import random
from statistics import fmean, pstdev

SCALE = (1, 2, 3, 4, 5)


def mean_absolute_difference(pairs: list[tuple[int, int]]) -> float:
    return fmean(abs(a - b) for a, b in pairs)


def share_within_one(pairs: list[tuple[int, int]]) -> float:
    return fmean(abs(a - b) <= 1 for a, b in pairs)


def weighted_kappa(pairs: list[tuple[int, int]]) -> float | None:
    """Quadratic weighted kappa: 1 - observed / chance squared disagreement.

    None when chance disagreement is zero (both sides always gave one score).
    """
    observed = fmean((a - b) ** 2 for a, b in pairs)
    first = [sum(a == score for a, _ in pairs) / len(pairs) for score in SCALE]
    second = [sum(b == score for _, b in pairs) / len(pairs) for score in SCALE]
    chance = sum(
        first[i] * second[j] * (SCALE[i] - SCALE[j]) ** 2
        for i in range(len(SCALE))
        for j in range(len(SCALE))
    )
    return None if chance == 0 else 1 - observed / chance


def stability(repeated: list[list[int]]) -> dict | None:
    """Spread of the scores one (answer, skill) got over repeated runs."""
    groups = [scores for scores in repeated if len(scores) > 1]
    if not groups:
        return None
    return {
        "n": len(groups),
        "identical": fmean(max(s) == min(s) for s in groups),
        "range": fmean(max(s) - min(s) for s in groups),
        "sd": fmean(pstdev(s) for s in groups),
    }


def bootstrap_interval(by_answer: dict[str, list[float]], rounds: int = 2000) -> tuple[float, float]:
    """95% interval for a mean, resampling whole answers, with a fixed seed.

    Whole answers, because the skills scored on one answer move together.
    """
    groups = [by_answer[key] for key in sorted(by_answer)]
    chooser = random.Random(0)
    means = []
    for _ in range(rounds):
        sample = [value for group in chooser.choices(groups, k=len(groups)) for value in group]
        means.append(fmean(sample))
    means.sort()
    return means[int(rounds * 0.025)], means[int(rounds * 0.975) - 1]
