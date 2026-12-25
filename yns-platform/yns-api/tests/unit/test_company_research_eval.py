"""Credential-free checks for the evaluation harness and its live reporting."""

import json
from decimal import Decimal
from unittest.mock import Mock

import pytest

from evals.company_research import run
from evals.company_research.fixtures import BIRCH, SCENARIOS, SMALL, SOUND
from evals.company_research.live import EMPLOYERS, collect_live, summarize
from evals.company_research.offline import evaluate_case


@pytest.fixture(scope="module")
def workflow():
    return run.load_workflow()


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda scenario: scenario.name)
def test_synthetic_workflow(scenario, workflow, monkeypatch):
    from app.services.company_research import service

    attempted_live = []

    def forbidden(*_args, **_kwargs):
        attempted_live.append(True)
        raise AssertionError("A live dependency was selected in an offline case.")

    for name in ("tavily_search", "public_page", "gemini_decision", "gemini_select", "gemini_verify"):
        monkeypatch.setattr(service, name, forbidden)
    result = evaluate_case(scenario, *workflow)

    assert not attempted_live
    assert result["problems"] == []


def fake_result(*, cost=0.01, metered_model_cost=0.002):
    return {
        "status": "ready",
        "claims": [{"source_url": BIRCH, "text": SOUND, "excerpt": SOUND}],
        "metrics": {
            "searches": 1,
            "page_reads": 1,
            "model_calls": 3,
            "graph_steps": 6,
            "elapsed_ms": 10,
            "estimated_max_cost_usd": cost,
            "metered_model_cost_usd": metered_model_cost,
            "model_responses_metered": 2,
        },
    }


def test_offline_audit_rejects_even_an_expected_excerpt_if_the_page_was_never_read():
    result = evaluate_case(SMALL, lambda *_args, **_kwargs: fake_result(), dict)
    assert "A claim did not match a page actually fetched for this interview." in result["problems"]


def test_preview_never_loads_workflow(monkeypatch, capsys):
    monkeypatch.setattr(run, "load_workflow", lambda: pytest.fail("Preview imported the workflow."))
    assert run.main(["--list-live"]) == 0
    assert "5 employer prompts" in capsys.readouterr().out


@pytest.mark.parametrize("args", [
    ["--live"],
    ["--output", "unexpected.json"],
    ["--allow-staging-vertex"],
    ["--employer", "Wikimedia Foundation"],
    ["--live", "--max-total-cost-usd", "invalid", "--output", "unexpected.json"],
])
def test_spending_is_gated_before_loading_workflow(args, monkeypatch):
    monkeypatch.setattr(run, "load_workflow", lambda: pytest.fail("The live workflow was started."))
    with pytest.raises(SystemExit) as exit_info:
        run.main(args)
    assert exit_info.value.code == 2


@pytest.mark.parametrize("key", [None, "   "])
def test_missing_tavily_access_stops_before_calls_or_output(key, tmp_path, capsys, monkeypatch):
    if key is None:
        monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    else:
        monkeypatch.setenv("TAVILY_API_KEY", key)
    monkeypatch.setenv("GCP_PROJECT_ID", "synthetic-project")
    monkeypatch.setattr(run, "load_workflow", lambda: pytest.fail("Missing Tavily access reached the workflow."))
    output = tmp_path / "live.json"
    with pytest.raises(SystemExit) as exit_info:
        run.main(["--live", "--max-total-cost-usd", "0.40", "--output", str(output)])
    assert exit_info.value.code == 2
    assert "Configure Tavily access" in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize(("project", "quota_project", "opt_in", "message"), [
    ("your-approved-project-id", "", False, "actual ID"),
    ("yns-interview-staging", "yns-interview-staging", False, "requires --allow-staging-vertex"),
    ("synthetic-project", "yns-interview-staging", False, "Set GOOGLE_CLOUD_QUOTA_PROJECT"),
    ("synthetic-project", "", True, "requires GCP_PROJECT_ID=yns-interview-staging"),
])
def test_unapproved_project_stops_before_calls_or_output(
    project, quota_project, opt_in, message, tmp_path, capsys, monkeypatch,
):
    monkeypatch.setenv("GCP_PROJECT_ID", project)
    monkeypatch.setenv("GOOGLE_CLOUD_QUOTA_PROJECT", quota_project)
    monkeypatch.setenv("TAVILY_API_KEY", "synthetic-key")
    monkeypatch.setattr(run, "load_workflow", lambda: pytest.fail("Unapproved project reached the workflow."))
    output = tmp_path / "live.json"
    arguments = ["--live", "--max-total-cost-usd", "0.40", "--output", str(output)]
    if opt_in:
        arguments.append("--allow-staging-vertex")
    with pytest.raises(SystemExit) as exit_info:
        run.main(arguments)
    assert exit_info.value.code == 2
    assert message in capsys.readouterr().err
    assert not output.exists()


def test_explicit_staging_opt_in_runs_the_five_employer_workflow(tmp_path, monkeypatch):
    monkeypatch.setenv("GCP_PROJECT_ID", "yns-interview-staging")
    monkeypatch.setenv("GOOGLE_CLOUD_QUOTA_PROJECT", "yns-interview-staging")
    monkeypatch.setenv("TAVILY_API_KEY", "synthetic-key")
    fake_research = Mock(return_value=fake_result())
    monkeypatch.setattr(run, "load_workflow", lambda: (fake_research, dict))

    assert run.main([
        "--live", "--allow-staging-vertex", "--max-total-cost-usd", "0.40",
        "--output", str(tmp_path / "live.json"),
    ]) == 0
    assert fake_research.call_count == 5


def test_live_smoke_test_uses_only_its_selected_employer_and_budget(tmp_path, monkeypatch):
    monkeypatch.setenv("GCP_PROJECT_ID", "yns-interview-staging")
    monkeypatch.setenv("GOOGLE_CLOUD_QUOTA_PROJECT", "yns-interview-staging")
    monkeypatch.setenv("TAVILY_API_KEY", "synthetic-key")
    fake_research = Mock(return_value=fake_result())
    monkeypatch.setattr(run, "load_workflow", lambda: (fake_research, dict))
    output = tmp_path / "smoke.json"

    assert run.main([
        "--live", "--allow-staging-vertex", "--employer", "Wikimedia Foundation",
        "--max-total-cost-usd", "0.08", "--output", str(output),
    ]) == 0
    fake_research.assert_called_once()
    assert fake_research.call_args.args == ("Wikimedia Foundation", "Education programs intern")
    assert fake_research.call_args.kwargs["limits"]["max_cost_usd"] == 0.08
    assert json.loads(output.read_text())["planned_employers"] == 1


def test_live_report_is_budgeted_and_can_be_reviewed_without_provider_calls(tmp_path, capsys, monkeypatch):
    requests = []

    def research(company, job_title, *, limits):
        requests.append((company, job_title, limits))
        return fake_result()

    monkeypatch.setenv("TAVILY_API_KEY", "synthetic-key")
    monkeypatch.setenv("GCP_PROJECT_ID", "synthetic-project")
    monkeypatch.delenv("GOOGLE_CLOUD_QUOTA_PROJECT", raising=False)
    monkeypatch.setattr(run, "load_workflow", lambda: (research, dict))
    report_file = tmp_path / "report.json"
    arguments = ["--live", "--max-total-cost-usd", "0.20", "--output", str(report_file)]
    assert run.main(arguments) == 0
    output = capsys.readouterr().out
    assert "unconfirmed charges" in output
    assert len(requests) == len(EMPLOYERS) == 5
    assert [(company, title) for company, title, _ in requests] == [
        (employer.name, employer.job_title) for employer in EMPLOYERS
    ]
    assert sum(Decimal(str(limits["max_cost_usd"])) for _, _, limits in requests) == Decimal("0.20")

    report = json.loads(report_file.read_text(encoding="utf-8"))
    initial_summary = summarize(report)
    assert initial_summary["source_support"]["unreviewed"] == 5
    assert initial_summary["usefulness"]["unreviewed"] == 5
    assert Decimal(initial_summary["estimated_max_cost_usd"]) == Decimal("0.05")
    assert Decimal(initial_summary["metered_model_cost_usd"]) == Decimal("0.01")
    assert initial_summary["model_responses_metered"] == 10
    assert initial_summary["model_calls_without_confirmed_usage"] == 5
    assert initial_summary["tavily_basic_credits_at_most"] == 5

    report["runs"][0]["claims"][0]["review"]["support"] = "supported"
    report["runs"][0]["review"]["usefulness"] = "useful"
    report_file.write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.setattr(run, "load_workflow", lambda: pytest.fail("Human review imported the workflow."))
    assert run.main(["--review", str(report_file)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["source_support"]["supported"] == 1
    assert summary["usefulness"]["useful"] == 1


def test_live_runner_stops_after_a_contract_or_budget_failure():
    requests = []

    def research(*_args, **_kwargs):
        requests.append(True)
        return fake_result(cost=0.03)

    report = collect_live(research, dict, Decimal("0.10"))
    assert len(report["runs"]) == len(requests) == 1
    assert summarize(report)["contract_failures"] == 1
    assert "estimated_max_cost_usd exceeded its configured limit." in report["runs"][0]["problems"]


def test_report_distinguishes_candidates_attempts_and_readable_hosts(workflow):
    from dataclasses import replace

    unavailable = "https://jobs.example/open"
    skipped = "https://news.example/story"
    scenario = replace(
        SMALL, search_urls=(unavailable, BIRCH, skipped),
        decisions=(SMALL.decisions[0], {"action": "read", "url": unavailable}, *SMALL.decisions[1:]),
    )
    report = evaluate_case(scenario, *workflow)
    assert not report["problems"]
    assert report["metrics"]["candidate_hosts"] == ["jobs.example", "birch-amp.example", "news.example"]
    assert report["metrics"]["attempted_page_hosts"] == ["jobs.example", "birch-amp.example"]
    assert report["metrics"]["readable_page_hosts"] == ["birch-amp.example"]
