"""Should a change be let through? Exit codes for ``evals.report --fail-if-worse``.

A gate that passes without evidence is no gate, so "can't judge" fails too, with
its own code: too few answers, nothing to compare, or a candidate that lost
scores the baseline has (broken output must not drop out of the comparison), or
fewer usable runs than were asked for. A candidate with a badly formed output or
an invented quote fails as worse.
"""

PASSED, WORSE, CANNOT_JUDGE = 0, 1, 3


def lost_pairs(old: dict, new: dict, owner: dict) -> int:
    """(answer, skill) pairs the baseline scored and the candidate never did."""
    return len((old.keys() & owner.keys()) - new.keys())


def judge(found: dict | None, lost: int, short: int, broken: int) -> tuple[int, str]:
    """``found`` is the result of ``report.regression``."""
    if found and found["verdict"] == "worse":
        return WORSE, "failed, the candidate is worse."
    if broken:
        return WORSE, f"failed, the candidate has {broken} bad formats or invented quotes."
    if lost:
        return CANNOT_JUDGE, f"failed, the candidate has no usable score for {lost} pairs the baseline scored."
    if short:
        return CANNOT_JUDGE, f"failed, {short} answers have fewer usable runs than were asked for."
    if found is None:
        return CANNOT_JUDGE, "failed, there is no verdict: no shared answers, or the saved minimum changes differ."
    if found["verdict"] == "too few answers to say":
        return CANNOT_JUDGE, f"failed, too few answers to say ({found['answers']})."
    return PASSED, f"passed, {found['verdict']}."
