"""Write a Markdown report from saved runs. No AI calls.

    python -m evals.report --baseline results/old.json --candidate results/new.json
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean

from pydantic import ValidationError

from app.core.assistants.quotes import checked_quote
from app.core.schemas.evaluation import TurnEvaluation
from evals import common, cost, gate, metrics, sheets
from evals.errors import Refused
from evals.run import check_sheet, prepare_folder
from evals.tables import number as _number
from evals.tables import table as _table

# Below this many shared answers, no better or worse verdict is given.
MIN_ANSWERS_FOR_VERDICT = 10


def load_version(paths: list[Path], include_holdout: bool, original_only: bool = False) -> dict:
    """The runs of one version, with holdout results dropped unless asked for.

    Holdout answers are recognised by id, whatever the file says it holds.
    """
    holdout = common.holdout_ids()
    runs = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    identities = {(run["prompt_version"], run["model"]) for run in runs}
    if len(identities) > 1:
        raise ValueError("Files given for one version differ in prompt version or model.")
    records, dropped = [], 0
    times, asked, set_of = Counter(), Counter(), {}
    style_limits, min_changes = set(), set()
    for run in runs:
        # A file that doesn't say how many runs it asked for can't have enough.
        asked[run.get("set")] += run.get("repeats", float("inf"))
        for record in run["results"]:
            new = ":" not in record["id"] and record["id"] not in common.ORIGINAL_ANSWERS
            if original_only and new:
                continue
            if record["id"] in holdout and not include_holdout:
                dropped += 1
                continue
            # Run n is the nth scoring of each answer, across all the files.
            times[record["id"]] += 1
            set_of[record["id"]] = run.get("set")
            records.append({**record, "repeat": times[record["id"]]})
            # Each setting matters only to the runs it is used to judge.
            if ":" in record["id"]:
                style_limits.add(run.get("style_limit"))
            else:
                min_changes.add(run.get("min_regression_change"))
    if len(style_limits) > 1:
        raise ValueError("Files given for one version saved different style limits.")
    if len(min_changes) > 1:
        raise ValueError("Files given for one version saved different minimum regression changes.")
    if not records:
        raise ValueError(
            "No results to report. Holdout results are left out unless --include-holdout is given."
        )
    version, model = identities.pop()
    return {
        "prompt_version": version,
        "model": model,
        "fingerprints": sorted({run["prompt_fingerprint"] for run in runs}),
        "dates": sorted(run["date"] for run in runs),
        "records": records,
        "expected": {item_id: asked[name] for item_id, name in set_of.items()},
        "dropped": dropped,
        "style_limit": next(iter(style_limits), None),
        "min_change": next(iter(min_changes), None),
    }


def all_items() -> dict[str, dict]:
    return {item["id"]: item for name in common.SETS for item in common.load_items(name)}


def valid_evaluation(record: dict, item: dict) -> TurnEvaluation | None:
    """The saved evaluation, if all of it is valid and it scores exactly the item's skills."""
    try:
        evaluation = TurnEvaluation.model_validate(record.get("evaluation"))
    except ValidationError:
        return None
    if sorted(d.name for d in evaluation.dimensions) != sorted(item["skills"]):
        return None
    return evaluation


def check_format(records: list[dict], items: dict[str, dict]) -> dict:
    """Are the saved evaluations well formed, and their quotes real?"""
    found = {"calls": len(records), "failed": 0, "bad_format": [], "bad_quote": [], "quotes": 0, "removed": 0}
    for record in records:
        if "evaluation" not in record:
            found["failed"] += 1
            continue
        item = items[record["id"]]
        found["removed"] += record.get("quotes_removed", 0)
        if valid_evaluation(record, item) is None:
            found["bad_format"].append(record["id"])
        try:
            evaluation = TurnEvaluation.model_validate(record["evaluation"])
        except ValidationError:
            continue
        for dimension in evaluation.dimensions:
            if dimension.quote is None:
                continue
            found["quotes"] += 1
            if checked_quote(dimension.quote, item["answer"]) is None:
                found["bad_quote"].append(record["id"])
    return found


def short_of_runs(version: dict, items: dict[str, dict]) -> int:
    """Answers with fewer well formed evaluations than the runs asked for."""
    usable = Counter(r["id"] for r in version["records"] if valid_evaluation(r, items[r["id"]]))
    return sum(usable[item_id] < runs for item_id, runs in version["expected"].items())


def scores_by_key(records: list[dict], items: dict[str, dict]) -> dict[tuple[str, str], dict]:
    """(item id, skill) -> {repeat: score}, from well formed evaluations only."""
    scores = defaultdict(dict)
    for record in records:
        evaluation = valid_evaluation(record, items[record["id"]])
        for dimension in evaluation.dimensions if evaluation else []:
            scores[(record["id"], dimension.name)][record["repeat"]] = dimension.score
    return dict(scores)


def scored_every_run(records: list[dict], scores: dict) -> set[tuple[str, str]]:
    """The (answer, skill) pairs with a usable score from every call made for the answer."""
    calls = Counter(record["id"] for record in records)
    return {key for key, repeats in scores.items() if len(repeats) == calls[key[0]]}


def agreement(scores: dict, owner: dict) -> dict | None:
    """Each run is compared with the owner on its own, and the figures averaged."""
    runs = defaultdict(list)
    for key, repeats in scores.items():
        if key in owner:
            for repeat, value in repeats.items():
                runs[repeat].append((value, owner[key]))
    if not runs:
        return None
    keys = [key for key in scores if key in owner]
    kappas = [k for k in map(metrics.weighted_kappa, runs.values()) if k is not None]
    return {
        "answers": len({answer_id for answer_id, _ in keys}),
        "scores": len(keys),
        "mad": fmean(map(metrics.mean_absolute_difference, runs.values())),
        "within_one": fmean(map(metrics.share_within_one, runs.values())),
        "kappa": fmean(kappas) if kappas else None,
    }


def style_differences(scores: dict, items: dict[str, dict]) -> dict[str, dict]:
    """Variant minus reference, per pair type, using each version's mean score."""
    differences = defaultdict(list)
    pairs = defaultdict(set)
    for (item_id, skill), repeats in scores.items():
        pair_id, _, version = item_id.partition(":")
        other = scores.get((f"{pair_id}:variant", skill))
        if version != "reference" or not other:
            continue
        style = items[item_id]["style"]
        differences[style].append(fmean(other.values()) - fmean(repeats.values()))
        pairs[style].add(pair_id)
    return {
        style: {
            "pairs": len(pairs[style]),
            "scores": len(values),
            "signed": fmean(values),
            "absolute": fmean(map(abs, values)),
        }
        for style, values in sorted(differences.items())
    }


def regression(old: dict, new: dict, owner: dict, minimum: float) -> dict | None:
    """Change in distance from the owner on the (answer, skill) pairs both versions scored."""
    keys = [key for key in old if key in new and key in owner]
    if not keys:
        return None
    change, shift = defaultdict(list), []
    for key in keys:
        distance = lambda scores: fmean(abs(value - owner[key]) for value in scores[key].values())
        change[key[0]].append(distance(new) - distance(old))
        shift.append(fmean(new[key].values()) - fmean(old[key].values()))
    low, high = metrics.bootstrap_interval(change)
    average = fmean(value for values in change.values() for value in values)
    # Rounded so that float error can't put a change just under the minimum.
    large_enough = round(abs(average), 9) >= minimum
    if len(change) < MIN_ANSWERS_FOR_VERDICT:
        verdict = "too few answers to say"
    elif low > 0 and large_enough:
        verdict = "worse"
    elif high < 0 and large_enough:
        verdict = "better"
    else:
        verdict = "no clear difference"
    return {
        "answers": len(change),
        "scores": len(keys),
        "change": average,
        "low": low,
        "high": high,
        "shift": fmean(shift),
        "verdict": verdict,
    }


def build_report(
    versions: dict[str, dict],
    sheet: Path | None = None,
    second_sheet: Path = common.SECOND_SHEET,
    include_holdout: bool = False,
    original_only: bool = False,
) -> str:
    sheet = sheet or common.SHEET
    check_sheet(sheet, common.ORIGINAL_ANSWERS if original_only else None)
    if common.expanded() and not original_only:
        # Refused unless both sheets are locked and the people were compared.
        sheets.locked_scores()
        sheets.require_agreement()
    items = all_items()
    names = list(versions)
    scores = {name: scores_by_key(v["records"], items) for name, v in versions.items()}
    owner = common.read_sheet(sheet)
    second = common.read_sheet(second_sheet) if second_sheet.exists() else {}
    if not include_holdout:
        holdout = common.holdout_ids()
        second = {key: value for key, value in second.items() if key[0] not in holdout}
    answers = set(common.answer_skills())
    if original_only:
        answers &= common.ORIGINAL_ANSWERS
        owner = {key: value for key, value in owner.items() if key[0] in answers}
        second = {key: value for key, value in second.items() if key[0] in answers}

    lines = ["# Evaluator report", ""]
    lines += [f"Owner scores are **one person's judgment**, not a ground truth. With {len(answers)} answers only large differences show.", ""]
    if include_holdout:
        lines += ["**Includes holdout results. Do not use this report to adjust prompts.**", ""]
    else:
        dropped = sum(v["dropped"] for v in versions.values())
        lines += [f"Holdout results are not included ({dropped} saved calls left out).", ""]
    lines += _table(
        ["Version", "Prompt", "Model", "Prompt fingerprint", "Run dates"],
        [
            [name, v["prompt_version"], v["model"], ", ".join(v["fingerprints"]), ", ".join(d[:10] for d in v["dates"])]
            for name, v in versions.items()
        ],
    )

    lines += ["## Quotes and format", ""]
    rows = []
    for name, version in versions.items():
        found = check_format(version["records"], items)
        rows.append([
            name, found["calls"], found["failed"], len(found["bad_format"]),
            f"{found['removed']} of {found['removed'] + found['quotes']}", len(found["bad_quote"]),
        ])
    lines += _table(["Version", "Calls", "Failed", "Bad format", "Invented quotes removed", "Invented quotes kept"], rows)

    lines += cost.section(versions)

    lines += ["## Stability", "", "Spread of one answer's score on one skill across repeated runs.", ""]
    rows = []
    for name in names:
        found = metrics.stability([list(repeats.values()) for repeats in scores[name].values()])
        rows.append(
            [name, found["n"], f"{found['identical']:.0%}", _number(found["range"]), _number(found["sd"])]
            if found else [name, 0, "needs 2 or more runs", "-", "-"]
        )
    lines += _table(["Version", "n (answer, skill)", "Same every run", "Mean range", "Mean SD"], rows)

    lines += ["## Style difference", ""]
    rows = []
    for name in names:
        limit = versions[name]["style_limit"]
        for style, found in style_differences(scores[name], items).items():
            within = "no limit set" if limit is None else ("yes" if found["absolute"] <= limit else "no")
            rows.append([name, style, found["pairs"], found["scores"], f"{found['signed']:+.2f}", _number(found["absolute"]), "not set" if limit is None else limit, within])
    if rows:
        lines += [
            "Variant minus reference. The limit saved with each run is compared with the mean absolute difference, which run-to-run noise also raises; read it beside Stability.",
            "",
        ]
        lines += _table(["Version", "Pair type", "Pairs", "Scores", "Mean difference", "Mean absolute", "Limit", "Within limit"], rows)
    else:
        lines += ["No style pair results.", ""]

    lines += ["## Agreement with the owner", ""]
    lines += [
        "- **Mean absolute difference:** average gap in points; 0 is a perfect match.",
        "- **Within one:** share of scores no more than one point apart.",
        "- **Weighted kappa:** agreement beyond chance, larger gaps counting much more; 1 is perfect, 0 is chance.",
        "",
    ]
    # One set of pairs for every re-scored row, AI and owner alike.
    rescored = {key for key in second if key in owner}
    shared = set(rescored)
    for name in names:
        shared &= scored_every_run(versions[name]["records"], scores[name])
    head = ["Comparison", "n answers", "n scores", "Mean abs. difference", "Within one", "Weighted kappa"]
    rows = []
    for name in names:
        groups = [("all scored", owner), ("re-scored only", {key: owner[key] for key in shared})]
        for label, chosen in groups:
            found = agreement(scores[name], chosen)
            if found:
                rows.append([f"{name} vs owner, {label}", found["answers"], found["scores"], _number(found["mad"]), f"{found['within_one']:.0%}", _number(found["kappa"])])
    lines += _table(head, rows) if rows else ["No results for the scored answers.", ""]

    lines += ["## Owner's own consistency", ""]
    if rescored:
        lines += [
            f"Re-scored pairs left out, here and in the re-scored rows above, because not every run scored them: {len(rescored - shared)} of {len(rescored)}.",
            "",
        ]
    pairs = [(second[key], owner[key]) for key in sorted(shared)]
    if pairs:
        lines += _table(head, [[
            "second sheet vs first", len({key[0] for key in shared}), len(pairs),
            _number(metrics.mean_absolute_difference(pairs)),
            f"{metrics.share_within_one(pairs):.0%}", _number(metrics.weighted_kappa(pairs)),
        ]])
    else:
        lines += ["No second sheet scores to compare." if not rescored else "No shared pairs to compare.", ""]

    lines += ["## Regression", ""]
    minimums = {v["min_change"] for v in versions.values()}
    minimum = next(iter(minimums)) if len(minimums) == 1 else None
    found = None
    if len(names) == 2 and minimum is not None:
        found = regression(scores[names[0]], scores[names[1]], owner, minimum)
    if found:
        lines += [
            f"**{found['verdict']}**, on {found['answers']} answers and {found['scores']} scores both versions have.",
            "",
            f"- Change in distance from the owner ({names[1]} minus {names[0]}; negative is closer): {found['change']:+.2f}, 95% interval {found['low']:+.2f} to {found['high']:+.2f}.",
            f"- Average score moved {found['shift']:+.2f} points.",
            f"- Better or worse needs an interval that excludes 0 and a change of at least {minimum} points, as saved with the runs.",
            "- Check the tables above for quotes, stability and style.",
            "",
        ]
    else:
        lines += ["No verdict: it needs two versions that scored the same answers and saved the same minimum change.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.report", description=__doc__.split("\n")[0])
    parser.add_argument("--baseline", type=Path, nargs="+", required=True, help="saved runs of the current version")
    parser.add_argument("--candidate", type=Path, nargs="+", help="saved runs of the new version")
    parser.add_argument("--second-sheet", type=Path, default=common.SECOND_SHEET)
    parser.add_argument("--include-holdout", action="store_true", help="final checks only, never while tuning")
    parser.add_argument(
        "--original-set",
        action="store_true",
        help="only the 40 answers the owner scored alone, and the style pairs; needs no second scorer",
    )
    parser.add_argument("--out", type=Path, help="report file (default: evals/results/report-<time>.md)")
    parser.add_argument(
        "--fail-if-worse",
        action="store_true",
        help=f"exit {gate.WORSE} if the candidate is worse, {gate.CANNOT_JUDGE} if that can't be judged",
    )
    args = parser.parse_args(argv)
    if args.fail_if_worse and not args.candidate:
        parser.error("--fail-if-worse needs --candidate")
    try:
        chosen = (args.include_holdout, args.original_set)
        versions = {"baseline": load_version(args.baseline, *chosen)}
        if args.candidate:
            versions["candidate"] = load_version(args.candidate, *chosen)
        text = build_report(
            versions,
            second_sheet=args.second_sheet,
            include_holdout=args.include_holdout,
            original_only=args.original_set,
        )
    except (ValueError, Refused) as refusal:
        print(f"Refused: {refusal}", file=sys.stderr)
        return 2
    out = args.out
    if out is None:
        prepare_folder(common.RESULTS)
        out = common.RESULTS / f"report-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.md"
    out.write_text(text, encoding="utf-8")
    print(f"Wrote {out}")
    if not args.fail_if_worse:
        return 0
    items = all_items()
    old, new = (scores_by_key(v["records"], items) for v in versions.values())
    owner = common.read_sheet(common.SHEET)
    minimums = {v["min_change"] for v in versions.values()}
    found = None
    if len(minimums) == 1 and None not in minimums:
        found = regression(old, new, owner, minimums.pop())
    outputs = check_format(versions["candidate"]["records"], items)
    code, message = gate.judge(
        found,
        gate.lost_pairs(old, new, owner),
        sum(short_of_runs(v, items) for v in versions.values()),
        len(outputs["bad_format"]) + len(outputs["bad_quote"]),
    )
    print(f"Gate: {message}", file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
