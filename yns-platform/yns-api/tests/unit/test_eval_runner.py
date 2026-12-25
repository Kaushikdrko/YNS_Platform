"""The evaluation runner, with a fake evaluator. Nothing here calls Gemini."""

import json
import logging

import pytest

from app.core.schemas.evaluation import TurnEvaluation
from evals import common, eval_settings, run


def fill_sheet(path, blank=0):
    """A synthetic sheet: every score 3, except the first ``blank`` lines."""
    lines = []
    for answer_id, skills in common.answer_skills().items():
        lines.append(f"## {answer_id}")
        for skill in skills:
            lines.append(f"- {skill}: {'____' if blank > 0 else 3}")
            blank -= 1
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def fake_evaluator(question, answer, profile):
    logging.getLogger("app.services.gemini_client").info(
        "ai_attempt",
        extra={"data": {"model": "fake", "input_tokens": 10, "output_tokens": 5, "thought_tokens": None}},
    )
    logging.getLogger("app.core.assistants.quotes").warning("quotes_removed", extra={"data": {"count": 1}})
    return TurnEvaluation(
        dimensions=[{"name": skill, "score": 3, "rationale": "r"} for skill in question.rubric_focus],
        overall=3,
        notable_strengths=[],
        notable_gaps=["g"],
    )


def never_called(*_):
    raise AssertionError("the evaluator must not be called")


@pytest.fixture
def scored(monkeypatch, tmp_path):
    """Stand a complete synthetic sheet in for the owner's."""
    monkeypatch.setattr(common, "SHEET", fill_sheet(tmp_path / "complete.md"))


@pytest.mark.parametrize("set_name", ["tuning", "holdout", "style"])
def test_spend_calls_nothing_while_the_sheet_is_incomplete(monkeypatch, tmp_path, set_name):
    monkeypatch.setattr(eval_settings, "STYLE_LIMIT", 0.5)
    monkeypatch.setattr(common, "SHEET", fill_sheet(tmp_path / "sheet.md", blank=1))
    calls = []
    out = tmp_path / "out"
    args = [set_name, "--spend", "--price", "1", "1", "--out", str(out)]
    assert run.main(args, evaluator=lambda *a: calls.append(a)) == 2
    assert calls == []
    assert not out.exists()


def test_unwritable_folder_fails_before_any_call(scored, monkeypatch, tmp_path):
    monkeypatch.setattr(eval_settings, "STYLE_LIMIT", 0.5)
    out = tmp_path / "out"
    out.mkdir()
    out.chmod(0o500)
    calls = []
    try:
        with pytest.raises(PermissionError):
            run.main(["style", "--spend", "--out", str(out)], evaluator=lambda *a: calls.append(a))
    finally:
        out.chmod(0o700)
    assert calls == []


@pytest.mark.parametrize("set_name", ["tuning", "holdout"])
def test_answers_are_refused_until_every_score_is_filled(tmp_path, set_name):
    with pytest.raises(run.Refused):
        run.check_allowed(set_name, fill_sheet(tmp_path / "sheet.md", blank=1))
    with pytest.raises(run.Refused):
        run.check_allowed(set_name, tmp_path / "absent.md")
    run.check_allowed(set_name, fill_sheet(tmp_path / "sheet.md"))


def test_style_pairs_wait_for_an_agreed_limit(scored, monkeypatch):
    monkeypatch.setattr(eval_settings, "STYLE_LIMIT", None)
    with pytest.raises(run.Refused):
        run.check_allowed("style")
    monkeypatch.setattr(eval_settings, "STYLE_LIMIT", 0.5)
    run.check_allowed("style")


def test_nothing_is_spent_without_the_flag(scored, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(eval_settings, "STYLE_LIMIT", 0.5)
    out = tmp_path / "out"
    assert run.main(["style", "--repeats", "2", "--out", str(out)], evaluator=never_called) == 0
    printed = capsys.readouterr().out
    assert "32 answers x 2 = 64 calls" in printed
    assert "Estimated cost" in printed
    assert not out.exists()


def test_refused_run_never_calls_the_evaluator(monkeypatch, tmp_path):
    monkeypatch.setattr(eval_settings, "STYLE_LIMIT", None)
    out = tmp_path / "out"
    assert run.main(["style", "--spend", "--out", str(out)], evaluator=never_called) == 2
    assert not out.exists()


def test_paid_run_saves_versions_tokens_and_removed_quotes(scored, monkeypatch, tmp_path):
    monkeypatch.setattr(eval_settings, "STYLE_LIMIT", 0.5)
    out = tmp_path / "out"
    args = ["style", "--repeats", "2", "--spend", "--price", "1", "1", "--out", str(out)]
    assert run.main(args, evaluator=fake_evaluator) == 0
    saved = json.loads(next(out.glob("*.json")).read_text())
    assert (saved["model"], saved["set"], saved["style_limit"]) == ("fake", "style", 0.5)
    assert saved["min_regression_change"] == 0.1
    assert saved["prompt_version"] and saved["date"] and saved["prompt_fingerprint"]
    assert len(saved["results"]) == 64
    first = saved["results"][0]
    assert (first["input_tokens"], first["output_tokens"], first["thought_tokens"]) == (10, 5, 0)
    assert first["quotes_removed"] == 1
    assert (out / ".gitignore").read_text() == "*\n"


def test_repeated_failures_stop_the_run(tmp_path):
    def broken(*_):
        raise RuntimeError("secret detail")

    path = tmp_path / "run.json"
    saved = run.score("style", common.load_items("style"), 3, broken, path, "fake")
    assert [record["error"] for record in saved["results"]] == ["RuntimeError"] * 3
    assert "secret detail" not in path.read_text()


def test_estimate():
    items = common.load_items("style")[:2]
    plan = run.estimate(items, 3, (1.0, 2.0))
    assert plan["calls"] == 6
    assert plan["output_tokens"] == 6 * eval_settings.ESTIMATED_OUTPUT_TOKENS
    assert plan["cost"] == pytest.approx((plan["input_tokens"] + 2 * plan["output_tokens"]) / 1_000_000)
