"""Lock the two scorers' sheets, then compare the people, then the AI. No AI calls.

    python -m evals.people lock owner        # and: lock second
    python -m evals.people agreement         # person against person, recorded
    python -m evals.people ai --baseline results/run.json [--candidate results/new.json]
"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from evals import agreement, common, report, sheets
from evals.errors import Refused
from evals.run import prepare_folder

PERSON_LABEL = "second minus owner"


def write(text: str, name: str, out: Path | None) -> None:
    if out is None:
        prepare_folder(common.RESULTS)
        out = common.RESULTS / f"{name}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.md"
    out.write_text(text, encoding="utf-8")
    print(f"Wrote {out}")


def agreement_report(out: Path | None) -> None:
    """Every answer both people scored, holdout too: no AI score is involved."""
    people = sheets.locked_scores()
    owner, second = (agreement.as_runs(people[name]) for name in sheets.SCORERS)
    keys = owner.keys() & second.keys()
    if not keys:
        raise Refused("The two sheets have no scores in common.")
    lines = ["# Agreement between the two people", ""]
    lines += agreement.comparison_table([(PERSON_LABEL, second, owner)], keys)
    write("\n".join(lines), "agreement", out)
    found = agreement.measure(second, owner, keys)
    figures = found["figures"] or {}
    sheets.record_agreement({
        "answers": found["answers"],
        "scores": found["scores"],
        **{name: figure[0] for name, figure in figures.items()},
    })


def ai_section(versions: dict[str, dict]) -> list[str]:
    """Each version against each person, beside person against person, on the same pairs.

    Refused unless both sheets are locked and the people's agreement was reported.
    """
    people = sheets.locked_scores()
    sheets.require_agreement()
    owner, second = (agreement.as_runs(people[name]) for name in sheets.SCORERS)
    items = report.all_items()
    scores = {name: report.scores_by_key(v["records"], items) for name, v in versions.items()}
    both = owner.keys() & second.keys()
    # Holdout answers without results (dropped unless asked for) fall out here.
    keys = set(both)
    for name, version in versions.items():
        keys &= report.scored_every_run(version["records"], scores[name])
    scored_ids = {record["id"] for v in versions.values() for record in v["records"]}
    wanted = sum(key[0] in scored_ids for key in both)
    comparisons = [(PERSON_LABEL, second, owner)]
    for name in versions:
        comparisons += [(f"{name} minus owner", scores[name], owner), (f"{name} minus second", scores[name], second)]
    return [
        "## AI against the two people",
        "",
        f"Pairs both people scored and every run scored: {len(keys)}. Left out because a run failed them: {wanted - len(keys)}.",
        "",
        *agreement.comparison_table(comparisons, keys),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.people", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("lock", help="record a finished sheet").add_argument("scorer", choices=sheets.SCORERS)
    commands.add_parser("agreement", help="person against person").add_argument("--out", type=Path)
    ai = commands.add_parser("ai", help="AI against each person")
    ai.add_argument("--baseline", type=Path, nargs="+", required=True)
    ai.add_argument("--candidate", type=Path, nargs="+")
    ai.add_argument("--include-holdout", action="store_true", help="final checks only, never while tuning")
    ai.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "lock":
            found = sheets.lock(args.scorer)
            print(f"Locked {args.scorer}: {found['answers']} answers, at {found['locked']}.")
        elif args.command == "agreement":
            agreement_report(args.out)
        else:
            versions = {"baseline": report.load_version(args.baseline, args.include_holdout)}
            if args.candidate:
                versions["candidate"] = report.load_version(args.candidate, args.include_holdout)
            write("\n".join(ai_section(versions)), "people-ai", args.out)
    except (ValueError, Refused) as refusal:
        print(f"Refused: {refusal}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
