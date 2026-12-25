"""demo/record.py, the demo's only paid step. No call here reaches Gemini."""

import json
from dataclasses import replace

import pytest

from app.core.assistants.quotes import checked_quote
from app.services import fake_gemini, gemini_client
from demo import record


@pytest.fixture
def provider(monkeypatch, tmp_path):
    monkeypatch.setattr(record, "settings", replace(record.settings, gcp_project_id=record.PROJECT))
    monkeypatch.setattr(record, "OUTPUT", tmp_path / "recorded_interview.json")
    monkeypatch.setattr(fake_gemini, "allows_fake_ai", lambda _demo: True)
    fake = fake_gemini.FakeGemini(time_scale=0)
    calls = []
    real = fake.generate_content
    fake.generate_content = lambda **request: calls.append(request) or real(**request)
    monkeypatch.setattr(gemini_client, "_client", fake)
    return calls


def test_nothing_is_sent_without_the_flag(provider, capsys):
    record.main([])
    assert provider == [] and not record.OUTPUT.exists()
    assert "6 calls" in capsys.readouterr().out


def test_other_projects_are_refused(provider, monkeypatch):
    monkeypatch.setattr(record, "settings", replace(
        record.settings, gcp_project_id="yns-interview-platform", otp_bypass=False
    ))
    with pytest.raises(SystemExit):
        record.main(["--record"])
    assert provider == []


def test_a_recording_is_never_paid_for_twice(provider):
    record.main(["--record"])
    assert len(provider) == 6
    with pytest.raises(SystemExit):
        record.main(["--record"])
    assert len(provider) == 6


def test_the_file_holds_the_answers_and_feedback_that_quotes_them(provider):
    record.main(["--record"])
    saved = json.loads(record.OUTPUT.read_text())
    assert len(saved["turns"]) == 5 and saved["recorded_on"] and saved["model"]
    assert saved["report"]["strengths"]
    for turn in saved["turns"]:
        texts = [turn["answer_text"], (turn["follow_up"] or {}).get("reply_text") or ""]
        assert all(checked_quote(item["quote"], *texts) for item in turn["evaluation"]["dimensions"] if item["quote"])


def test_the_cost_is_shown_even_if_a_call_fails(provider, monkeypatch, capsys):
    def fail(*_args, **_kwargs):
        raise RuntimeError("no report")
    monkeypatch.setattr(record, "generate_report", fail)
    with pytest.raises(RuntimeError):
        record.main(["--record"])
    assert "5 attempts" in capsys.readouterr().out and not record.OUTPUT.exists()
