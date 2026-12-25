"""Evaluate company research offline, or explicitly authorize a live run."""

import argparse
import json
import os
from decimal import Decimal, InvalidOperation
from pathlib import Path
from unittest.mock import patch

from evals.company_research.fixtures import SCENARIOS
from evals.company_research.live import EMPLOYERS, collect_live, live_limits, summarize
from evals.company_research.offline import evaluate_case

STAGING_PROJECT = "yns-interview-staging"


def load_workflow():
    # Live credentials, if needed, come from the operator's environment.
    # The evaluation never reads the application's dotenv file.
    with patch("dotenv.load_dotenv", return_value=False):
        from app.services.company_research import ResearchLimits, research_company

    return research_company, ResearchLimits


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--live", action="store_true", help="call the live providers, which may charge money")
    modes.add_argument("--list-live", action="store_true", help="preview the public employer roster without calls")
    modes.add_argument("--review", type=Path, help="summarize a live JSON report after human review")
    parser.add_argument("--case", choices=[scenario.name for scenario in SCENARIOS], help="run one offline case")
    parser.add_argument(
        "--employer", action="append", choices=[employer.name for employer in EMPLOYERS],
        help="limit the live run to a roster employer; repeat to select more",
    )
    parser.add_argument("--max-total-cost-usd", help="authorize this total estimated budget in live mode")
    parser.add_argument("--output", type=Path, help="new JSON report path for live mode")
    parser.add_argument(
        "--allow-staging-vertex", action="store_true",
        help="authorize Vertex AI use in the YNS staging project for this live run",
    )
    args = parser.parse_args(argv)

    if not args.live and (args.max_total_cost_usd is not None or args.output is not None):
        parser.error("--max-total-cost-usd and --output require --live")
    if args.allow_staging_vertex and not args.live:
        parser.error("--allow-staging-vertex requires --live")
    if args.employer and not args.live:
        parser.error("--employer requires --live")
    if args.case and (args.live or args.list_live or args.review):
        parser.error("--case applies to offline runs only")
    if args.list_live:
        for employer in EMPLOYERS:
            note = f" ({employer.note})" if employer.note else ""
            print(f"{employer.name} / {employer.job_title}{note}")
        print(f"{len(EMPLOYERS)} employer prompts. Default per-employer cap $0.08. No provider calls made.")
        return 0
    if args.review:
        try:
            report = json.loads(args.review.read_text(encoding="utf-8"))
            summary = summarize(report)
        except (OSError, ValueError, TypeError, KeyError, InvalidOperation):
            parser.error("Could not read a valid live evaluation report.")
        print(json.dumps(summary, indent=2))
        return 0
    if args.live:
        if args.max_total_cost_usd is None or args.output is None:
            parser.error("--live requires a total estimated budget and a new JSON report path")
        roster = tuple(employer for employer in EMPLOYERS if not args.employer or employer.name in args.employer)
        try:
            total = Decimal(args.max_total_cost_usd)
            live_limits(total, roster)
        except (ValueError, InvalidOperation) as error:
            parser.error(str(error) if isinstance(error, ValueError) else "Invalid total estimated budget.")
        if not os.getenv("TAVILY_API_KEY", "").strip():
            parser.error("Configure Tavily access in the environment before the paid run.")
        project = os.getenv("GCP_PROJECT_ID", "").strip()
        if not project or project == "your-approved-project-id":
            parser.error("Set GCP_PROJECT_ID to the actual ID of your approved Vertex AI project.")
        if project == STAGING_PROJECT and not args.allow_staging_vertex:
            parser.error("Using staging Vertex AI requires --allow-staging-vertex.")
        if args.allow_staging_vertex and project != STAGING_PROJECT:
            parser.error("--allow-staging-vertex requires GCP_PROJECT_ID=yns-interview-staging.")
        if project != STAGING_PROJECT and os.getenv("GOOGLE_CLOUD_QUOTA_PROJECT", "").strip() == STAGING_PROJECT:
            parser.error("Set GOOGLE_CLOUD_QUOTA_PROJECT to your approved project before running.")

    try:
        research_company, make_limits = load_workflow()
    except ImportError as error:
        print(f"Could not import the company research workflow ({type(error).__name__}). Use the item 10 Python environment.")
        return 1

    if args.live:
        try:
            with args.output.open("x", encoding="utf-8") as destination:
                report = collect_live(research_company, make_limits, total, roster)
                json.dump(report, destination, indent=2)
                destination.write("\n")
        except FileExistsError:
            parser.error("The report path already exists. Use a new file.")
        except OSError:
            parser.error("The live report could not be written.")
        print(json.dumps(summarize(report), indent=2))
        print("Source support and usefulness require human review.")
        print("Reservations and metered token costs are estimates. Failed or abandoned calls may incur unconfirmed charges.")
        return int(any(run["problems"] for run in report["runs"]))

    scenarios = [scenario for scenario in SCENARIOS if args.case is None or args.case == scenario.name]
    passed = 0
    for scenario in scenarios:
        report = evaluate_case(scenario, research_company, make_limits)
        problems = report["problems"]
        passed += not problems
        print(f"{'FAIL' if problems else 'PASS'}  {scenario.name}")
        for problem in problems:
            print(f"  {problem}")
    print(f"{passed}/{len(scenarios)} offline cases passed. No live providers used.")
    return int(passed != len(scenarios))


if __name__ == "__main__":
    raise SystemExit(main())
