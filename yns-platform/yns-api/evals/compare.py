"""Compare two options on quality, latency and cost, by a rule saved before the run.

    python -m evals.compare --baseline results/old.json --candidate results/new.json

The candidate runs carry the rule (``evals.run ... --rule FILE``). No AI calls.
Needs both sheets locked and the people's agreement reported. With
``--include-holdout`` only holdout answers decide, and tuning is shown apart.
"""

import argparse
import json
import sys
from pathlib import Path

from evals import common, cost, gate, people, report, rules, sheets
from evals.errors import Refused
from evals.tables import table

ADOPT, KEEP, UNDECIDED = "adopt the candidate", "keep the baseline", "cannot decide"


def _change(found: dict | None) -> str:
    if found is None:
        return "not comparable"
    return (
        f"{found['change']:+.2f} ({found['low']:+.2f} to {found['high']:+.2f}), "
        f"{found['answers']} answers, {found['verdict']}"
    )


def decide(
    quality: dict | None, both: dict | None, lost: int, short: int, broken: int,
    old: dict, new: dict, rule: dict,
) -> tuple[str, list[list]]:
    """The decision, and one row for each part of the rule.

    ``quality`` and ``both`` are the change in distance from the owner, on every
    answer and on those the second scorer scored too. ``short`` and ``broken``
    mean what they do in the gate.
    """
    missing = quality is None or lost > 0
    if missing or quality["verdict"] == "too few answers to say":
        closer = None
    else:
        closer = quality["verdict"] == "better"
    rows = [[
        "Quality (change in distance from the owner)",
        _change(quality) if quality is None else f"{_change(quality)}; {lost} pairs lost",
        f"at least {rule['min_quality_gain']} closer",
        closer,
    ]]
    for label, field, limit, pattern in (
        ("Extra p95 ms", "p95_ms", rule["max_extra_p95_ms"], "{:+.0f}"),
        ("Extra dollars per 100 answers", "per_100", rule["max_extra_dollars_per_100"], "{:+.4f}"),
    ):
        if old[field] is None or new[field] is None:
            rows.append([label, cost.NOT_RECORDED, f"at most {limit}", None])
        elif field == "per_100" and (old["usage_missing"] or new["usage_missing"]):
            rows.append([label, "token usage missing for some calls", f"at most {limit}", None])
        else:
            extra = new[field] - old[field]
            # Rounded so that float error can't put a change just over the limit.
            rows.append([label, pattern.format(extra), f"at most {limit}", round(extra, 9) <= limit])
    met = [row[-1] for row in rows]
    # The two samples disagree if only the answers both people scored say worse.
    disputed = both is not None and both["verdict"] == "worse" and quality["verdict"] != "worse"
    if missing:
        decision = UNDECIDED
    elif broken:
        decision = KEEP
    elif short or disputed:
        decision = UNDECIDED
    else:
        decision = KEEP if False in met else UNDECIDED if None in met else ADOPT
    for row in rows:
        row[-1] = {True: "yes", False: "no", None: "unknown"}[row[-1]]
    return decision, rows


def weigh(versions: dict[str, dict], rule: dict) -> tuple[str, int, list[str]]:
    """The rule applied to these records: decision, shared answers, and the figures."""
    old, new = versions.values()
    shared = {r["id"] for r in old["records"]} & {r["id"] for r in new["records"]}
    if not shared:
        raise Refused("The two options scored no answers in common.")
    records = [[r for r in v["records"] if r["id"] in shared] for v in (old, new)]
    items = report.all_items()
    owner = common.read_sheet(common.SHEET)
    second = {answer_id for answer_id, _ in sheets.locked_scores()["second"]}
    before, after = (report.scores_by_key(chosen, items) for chosen in records)
    gain = rule["min_quality_gain"]
    both = report.regression(before, after, {k: v for k, v in owner.items() if k[0] in second}, gain)
    short = sum(report.short_of_runs(v, items) for v in (old, new))
    outputs = report.check_format(new["records"], items)
    broken = len(outputs["bad_format"]) + len(outputs["bad_quote"])
    decision, rows = decide(
        report.regression(before, after, owner, gain),
        both,
        # From every record: an answer the candidate never ran is lost too.
        gate.lost_pairs(*(report.scores_by_key(v["records"], items) for v in (old, new)), owner),
        short,
        broken,
        cost.summary(records[0], old["model"]),
        cost.summary(records[1], new["model"]),
        rule,
    )
    lines = table(["Part of the rule", "Found", "Rule", "Met"], rows)
    lines += [
        "Quality is judged against the owner's scores alone, as the owner scored every answer. "
        f"The same change on the answers both people scored: {_change(both)}. "
        "If only that one is worse, the answer is \"cannot decide\".",
        "",
    ]
    if broken:
        lines += [f"The candidate has {broken} bad formats or invented quotes, so it can't be adopted.", ""]
    if short:
        lines += [f"Answers with fewer usable runs than were asked for, over both options: {short}.", ""]
    return decision, len(shared), lines


def _only(versions: dict[str, dict], ids: set[str]) -> dict[str, dict]:
    return {
        name: {
            **v,
            "records": [r for r in v["records"] if r["id"] in ids],
            "expected": {i: runs for i, runs in v["expected"].items() if i in ids},
        }
        for name, v in versions.items()
    }


def build(versions: dict[str, dict], rule: dict, include_holdout: bool) -> str:
    tuning = None
    if include_holdout:
        tuning = _only(versions, common.split_ids("tuning"))
        versions = _only(versions, common.holdout_ids())
        if not all(v["records"] for v in versions.values()):
            raise Refused("The final choice needs holdout results from both options.")
    # First, so nothing about the AI is worked out until this is allowed.
    against_people = people.ai_section(versions)
    decision, count, figures = weigh(versions, rule)
    old, new = versions.values()
    shared = {r["id"] for r in old["records"]} & {r["id"] for r in new["records"]}
    records = [[r for r in v["records"] if r["id"] in shared] for v in (old, new)]
    items = report.all_items()
    lines = ["# Comparison of two options", ""]
    if include_holdout:
        lines += ["**Includes holdout results. Do not use this report to adjust prompts.**", ""]
    kind = "holdout answers" if include_holdout else "answers"
    lines += [f"**{decision}**, on the {count} {kind} both scored.", ""]
    lines += figures
    lines += ["Rule, as saved with the candidate run:", "", "```json", json.dumps(rule, indent=1), "```", ""]
    lines += table(
        ["Version", "Prompt", "Model", "Prompt fingerprint", "Failed calls", "Bad format", "Invented quotes kept"],
        [
            [name, v["prompt_version"], v["model"], ", ".join(v["fingerprints"]),
             found["failed"], len(found["bad_format"]), len(found["bad_quote"])]
            for name, v, found in zip(
                versions, (old, new), (report.check_format(chosen, items) for chosen in records)
            )
        ],
    )
    lines += cost.section({name: {**v, "records": chosen} for (name, v), chosen in zip(versions.items(), records)})
    lines += against_people
    if tuning:
        lines += ["", "## Tuning answers (shown only, they decide nothing)", ""]
        if all(v["records"] for v in tuning.values()):
            lines += weigh(tuning, rule)[2]
        else:
            lines += ["No tuning results from both options.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.compare", description=__doc__.split("\n")[0])
    parser.add_argument("--baseline", type=Path, nargs="+", required=True)
    parser.add_argument("--candidate", type=Path, nargs="+", required=True)
    parser.add_argument("--include-holdout", action="store_true", help="the final choice only")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        rule = rules.saved_rule(args.candidate)
        versions = {
            "baseline": report.load_version(args.baseline, args.include_holdout),
            "candidate": report.load_version(args.candidate, args.include_holdout),
        }
        people.write(build(versions, rule, args.include_holdout), "compare", args.out)
    except (ValueError, Refused) as refusal:
        print(f"Refused: {refusal}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
