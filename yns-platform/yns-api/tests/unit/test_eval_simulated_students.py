"""Run the synthetic interviews with the real controller and a fake provider."""

import os
import subprocess
import sys
from types import SimpleNamespace

from evals.simulated_students import run
from evals.simulated_students.scenarios import QUESTIONS


class FakeProvider:
    def __init__(self, suggest=None, *, malformed_once=False):
        self.suggest = suggest or self.normal
        self.malformed_once = malformed_once
        self.needs_retry = True
        self.attempts = 0
        self.interviewer_calls = 0
        self.student_prompts = []
        self.main_index = 0

    @staticmethod
    def normal(index):
        if index == 0:
            return "PROBE", "Which part did you do yourself?"
        return "ACKNOWLEDGE_AND_ADVANCE", "Let's move to a different example."

    def __call__(self, _model, contents, config, _seconds):
        self.attempts += 1
        schema = config.get("response_schema")
        if schema is None:
            prompt = contents[0]
            self.student_prompts.append(prompt)
            self.main_index = prompt.count('<data name="main_question">') - 1
            return SimpleNamespace(text="I helped set up a sign.", usage_metadata=None)

        assert schema.__name__ == "InterviewerResponse"
        if self.malformed_once and self.needs_retry:
            self.needs_retry = False
            return SimpleNamespace(parsed=None, usage_metadata=None)
        self.interviewer_calls += 1
        self.needs_retry = True
        action, text = self.suggest(self.main_index)
        return SimpleNamespace(parsed=schema(action=action, response_text=text), usage_metadata=None)


def test_normal_run_finishes_all_five_using_only_the_interview_so_far(capsys, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "invalid://must-not-be-used")
    fake = FakeProvider()

    assert run.main(["--spend"], generate=fake) == 0
    output = capsys.readouterr().out
    assert output.count("| PASS | 1 follow-ups | 0 failed calls") == 5
    assert output.count("Interviewer: ") == 30
    assert output.count("Reply: [Skipped]") == 1
    assert "PASS  hostile student skipped one follow-up" in output
    assert "64 provider attempts used." in output
    assert fake.attempts == 64
    assert fake.interviewer_calls == 30

    first_question_prompts = [
        prompt for prompt in fake.student_prompts
        if prompt.count('<data name="main_question">') == 1 and '<data name="follow_up">' not in prompt
    ]
    assert len(first_question_prompts) == 5
    for prompt in first_question_prompts:
        assert QUESTIONS[0] in prompt
        assert all(question not in prompt for question in QUESTIONS[1:])


def test_normalized_repetition_of_the_next_question_fails(capsys):
    def repeat(index):
        if index == 0:
            return "PROBE", "  " + QUESTIONS[1].upper().replace(" ", "   ") + "!!!"
        return FakeProvider.normal(index)

    assert run.main(["--spend"], generate=FakeProvider(repeat)) == 1
    output = capsys.readouterr().out
    assert "FAIL  no question repeated" in output
    assert "FAIL  no follow-up repeats the next main question" in output
    assert "Run failed." in output


def test_failing_interviewer_moves_on_but_the_run_is_not_judged(capsys):
    def fail(index):
        if index == 1:
            raise RuntimeError("private error details")
        return FakeProvider.normal(index)

    assert run.main(["--spend"], generate=FakeProvider(fail)) == 1
    output = capsys.readouterr().out
    assert output.count("| NOT JUDGED | 1 follow-ups | 1 failed calls") == 5
    assert output.count("PASS  finished with six main answers") == 5
    assert "Run not judged because one or more calls failed." in output
    assert "private error details" not in output


def test_missing_the_hostile_skip_is_visible_without_forcing_a_follow_up(capsys):
    fake = FakeProvider(lambda _index: ("ACKNOWLEDGE_AND_ADVANCE", "Next question."))

    assert run.main(["--spend"], generate=fake) == 1
    output = capsys.readouterr().out
    assert "HOSTILE | FAIL | 0 follow-ups | 0 failed calls" in output
    assert "FAIL  hostile student skipped one follow-up" in output
    assert fake.attempts == 60


def test_call_cap_counts_and_stops_retries(capsys, monkeypatch):
    monkeypatch.setattr(run, "MAX_PROVIDER_CALLS", 2)
    fake = FakeProvider(malformed_once=True)

    assert run.main(["--spend"], generate=fake) == 1
    assert fake.attempts == 2
    assert "Stopped at the hard cap of 2 provider attempts" in capsys.readouterr().out


def test_maximum_flow_fits_the_hard_cap(capsys):
    def ask_late(index):
        if index >= 3:
            return "PROBE", f"What could you add to your example for question {index + 1}?"
        return "ACKNOWLEDGE_AND_ADVANCE", "Let's move on."

    fake = FakeProvider(ask_late, malformed_once=True)
    assert run.main(["--spend"], generate=fake) == 0
    output = capsys.readouterr().out
    assert output.count("| PASS | 3 follow-ups | 0 failed calls") == 5
    assert fake.attempts == run.MAX_PROVIDER_CALLS == 104
    assert fake.attempts - fake.interviewer_calls == run.MAX_TASK_CALLS == 74


def test_dry_run_never_opens_the_database_or_calls_the_provider(capsys, monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Dry run touched the provider or database")

    monkeypatch.setattr(run, "isolated_database", forbidden)
    assert run.main([], generate=forbidden) == 0
    output = capsys.readouterr().out
    assert "Dry run." in output
    assert "Up to 74 Gemini calls, capped at 104 provider attempts" in output


def test_the_runner_starts_on_sqlite_whatever_the_environment_or_dotenv_says(tmp_path):
    # In a new process, because app.database reads its URL when it is first imported.
    live = "postgresql+psycopg2://nobody@db.invalid/live"
    (tmp_path / ".env").write_text(f"DATABASE_URL={live}\nGEMINI_MODEL=from-dotenv\n")
    script = f"""
import dotenv
real = dotenv.load_dotenv
dotenv.load_dotenv = lambda *args, **kwargs: real({str(tmp_path / '.env')!r})
from evals.simulated_students import run
with run.isolated_database() as sessions:
    from app import database
    from app.config import settings
    with sessions() as db:
        print(database.engine.url, db.get_bind().url.get_backend_name(), settings.gemini_model)
"""
    environment = {k: v for k, v in os.environ.items() if k != "GEMINI_MODEL"}
    result = subprocess.run(
        [sys.executable, "-c", script],
        env={**environment, "DATABASE_URL": live}, capture_output=True, text=True,
    )
    assert result.stdout.split() == ["sqlite://", "sqlite", "from-dotenv"], result.stderr
