"""Two scorers, locking, cost, comparing options and the gate, all on made-up data."""

import json
import logging

import pytest

from app.core.schemas.evaluation import TurnEvaluation
from evals import agreement, common, compare, cost, metrics, people, report, rules, run, sheets
from evals.errors import Refused

SKILLS = ["ownership", "specificity"]
# 100 answers, 60 for tuning and 40 held out: the size the set will grow to.
IDS = [f"a{i:02}" for i in range(1, 101)]
TUNING, HOLDOUT = IDS[:60], IDS[60:]
RULE = {"min_quality_gain": 0.1, "max_extra_p95_ms": 500, "max_extra_dollars_per_100": 0.05}
MODEL = "gemini-3.5-flash-lite"


def true_score(answer_id):
    return 2 + int(answer_id[1:]) % 3  # 2, 3 or 4


def write_sheet(path, ids, score=true_score):
    lines = []
    for answer_id in IDS:
        lines.append(f"## {answer_id}")
        lines += [f"- {s}: {score(answer_id) if answer_id in ids else '____'}" for s in SKILLS]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def made_up(monkeypatch, tmp_path):
    """Replace every data file and sheet, so no real one is read."""
    data = tmp_path / "data"
    data.mkdir()
    answers = [{"id": i, "skills": SKILLS, "answer": "I sorted the books."} for i in IDS]
    (data / "answers.json").write_text(json.dumps(answers))
    (data / "split.json").write_text(json.dumps({"tuning": TUNING, "holdout": HOLDOUT}))
    (data / "style_pairs.json").write_text("[]")
    monkeypatch.setattr(common, "DATA", data)
    monkeypatch.setattr(common, "SHEET", write_sheet(tmp_path / "owner.md", IDS))
    monkeypatch.setattr(common, "SECOND_SHEET", tmp_path / "absent.md")
    monkeypatch.setattr(
        common, "OTHER_SCORER_SHEET", write_sheet(tmp_path / "second.md", TUNING[:25] + HOLDOUT[:25])
    )
    monkeypatch.setattr(common, "LOCKS", tmp_path / "locks.json")


def saved_run(path, score=true_score, ids=TUNING, latency=1000, rule=None, **extra):
    records = [
        {
            "id": answer_id,
            "repeat": repeat,
            "evaluation": {
                "dimensions": [{"name": s, "score": score(answer_id), "rationale": "r"} for s in SKILLS],
                "overall": 3,
                "notable_strengths": [],
                "notable_gaps": ["g"],
            },
            "attempts": 1,
            "latency_ms": latency,
            "input_tokens": 1000,
            "cached_tokens": 0,
            "output_tokens": 400,
            "thought_tokens": 100,
            **extra,
        }
        for answer_id in ids
        for repeat in (1, 2)
    ]
    saved = {"set": "tuning", "repeats": 2, "prompt_version": "made-up", "prompt_fingerprint": "f", "model": MODEL, "date": "2027-01-01",
             "results": records, "style_limit": None, "min_regression_change": 0.1}
    if rule:
        saved["rule"] = rule
    path.write_text(json.dumps(saved))
    return path


def worse(answer_id):
    """What a deliberately worse prompt does: praise everything."""
    return 5


def lock_both():
    assert people.main(["lock", "owner"]) == 0
    assert people.main(["lock", "second"]) == 0


def compare_people(tmp_path):
    lock_both()
    assert people.main(["agreement", "--out", str(tmp_path / "a.md")]) == 0


def report_code(tmp_path, candidate, *flags, baseline_ids=TUNING):
    args = ["--baseline", str(saved_run(tmp_path / "old.json", ids=baseline_ids)),
            "--candidate", str(candidate), "--out", str(tmp_path / "report.md"), *flags]
    return report.main(args)


def gate_code(tmp_path, candidate, **baseline):
    compare_people(tmp_path)
    return report_code(tmp_path, candidate, "--fail-if-worse", **baseline)


def test_gate_fails_a_deliberately_worse_prompt(tmp_path):
    assert gate_code(tmp_path, saved_run(tmp_path / "new.json", worse)) == 1
    assert "**worse**, on 60 answers" in (tmp_path / "report.md").read_text()


def test_gate_passes_an_unchanged_prompt(tmp_path):
    assert gate_code(tmp_path, saved_run(tmp_path / "new.json")) == 0


def test_gate_cannot_pass_on_too_few_answers(tmp_path, capsys):
    """Both have the same five answers, so nothing is lost."""
    candidate = saved_run(tmp_path / "new.json", ids=TUNING[:5])
    assert gate_code(tmp_path, candidate, baseline_ids=TUNING[:5]) == 3
    assert "too few answers to say (5)" in capsys.readouterr().err


def test_gate_cannot_pass_with_lost_answers(tmp_path):
    assert gate_code(tmp_path, saved_run(tmp_path / "new.json", ids=TUNING[:40])) == 3


@pytest.mark.parametrize("flags", [[], ["--fail-if-worse"]])
def test_the_report_needs_both_people_for_the_expanded_set(tmp_path, flags):
    candidate = saved_run(tmp_path / "new.json")
    assert report_code(tmp_path, candidate, *flags) == 2
    lock_both()
    assert report_code(tmp_path, candidate, *flags) == 2
    assert not (tmp_path / "report.md").exists()
    assert people.main(["agreement", "--out", str(tmp_path / "a.md")]) == 0
    assert report_code(tmp_path, candidate, *flags) == 0


def test_the_original_set_needs_only_the_owner(tmp_path):
    write_sheet(common.SHEET, IDS[:40])
    candidate = saved_run(tmp_path / "new.json", ids=IDS)
    assert report_code(tmp_path, candidate, "--fail-if-worse", "--original-set", baseline_ids=IDS) == 0
    text = (tmp_path / "report.md").read_text()
    assert "With 40 answers" in text
    # The newer answers' saved calls are left out too: 40 answers x 2 runs.
    assert "| candidate | 80 |" in text
    assert "| candidate vs owner, all scored | 40 |" in text


def spoil(path, change):
    saved = json.loads(path.read_text())
    saved["repeats"] = 3
    records = []
    for record in saved["results"]:
        if record["repeat"] == 1:
            records += [json.loads(json.dumps({**record, "repeat": n})) for n in (1, 2, 3)]
    for record in records:
        change(record)
    saved["results"] = records
    path.write_text(json.dumps(saved))
    return path


def fail_two_runs(record):
    if record["repeat"] > 1:
        del record["evaluation"]
        record["error"] = "AITimeoutError"


def invent_a_quote(record):
    record["evaluation"]["dimensions"][0]["quote"] = "I painted the shelves"


def break_the_format(record):
    if record["id"] == "a01" and record["repeat"] == 1:
        record["evaluation"]["overall"] = 9


@pytest.mark.parametrize("change, code", [(fail_two_runs, 3), (invent_a_quote, 1), (break_the_format, 1)])
def test_gate_fails_broken_repeats(tmp_path, change, code):
    assert gate_code(tmp_path, spoil(saved_run(tmp_path / "new.json"), change)) == code


def test_gate_counts_runs_that_never_happened(tmp_path):
    path = saved_run(tmp_path / "new.json")
    saved = json.loads(path.read_text())
    # A run that stopped early: every answer once, and no error saved.
    saved["results"] = [r for r in saved["results"] if r["repeat"] == 1]
    path.write_text(json.dumps(saved))
    assert gate_code(tmp_path, path) == 3


def test_percentile_is_nearest_rank():
    values = list(range(20, 0, -1))
    assert (metrics.percentile(values, 50), metrics.percentile(values, 95)) == (10, 19)
    assert metrics.percentile([7], 95) == 7


def test_cost_per_100_answers(tmp_path):
    records = json.loads(saved_run(tmp_path / "run.json").read_text())["results"]
    found = cost.summary(records, MODEL)
    # (1000 * 0.33 + 500 * 2.75) / 1e6 dollars a call, times 100.
    assert found["per_100"] == pytest.approx(0.1705)
    assert (found["p50_ms"], found["p95_ms"], found["output_tokens"]) == (1000, 1000, 500)
    assert cost.summary(records, "unpriced")["per_100"] is None


def test_old_files_show_not_recorded(tmp_path):
    version = {"model": MODEL, "records": [{"id": "a01", "repeat": 1, "error": "AITimeoutError"}]}
    assert "| not recorded | not recorded | not recorded | not recorded | not recorded |" in "\n".join(
        cost.section({"old": version})
    )


def test_agreement_on_a_case_worked_by_hand():
    # Ten answers: eight agree, two are one point apart. Second is higher once, lower once.
    pairs = [(2, 2)] * 4 + [(4, 4)] * 4 + [(3, 2), (3, 4)]
    first = {(f"a{i}", "s"): {1: a} for i, (a, _) in enumerate(pairs)}
    second = {(f"a{i}", "s"): {1: b} for i, (_, b) in enumerate(pairs)}
    found = agreement.measure(first, second, set(first))
    values = {name: figure[0] for name, figure in found["figures"].items()}
    # Observed squared gap 2/10. Chance: mean a^2 = 9.8, mean b^2 = 10, means 3 and 3,
    # so 9.8 + 10 - 18 = 1.8. Kappa = 1 - 0.2/1.8.
    assert values == pytest.approx({"signed": 0, "mad": 0.2, "within_one": 1, "kappa": 1 - 0.2 / 1.8})
    _, low, high = found["figures"]["mad"]
    assert 0 <= low < 0.2 < high <= 0.6
    assert found["figures"]["within_one"] == (1, 1, 1)


def test_interval_resamples_whole_answers():
    """One answer with all the disagreement: a sample has it some whole number of times."""
    assert metrics.interval(list(range(2000))) == (50, 1949)
    groups = [[1, 1, 1], [0, 0, 0]]
    assert set(metrics.resample(groups, lambda s: sum(s) / len(s))) == {0, 0.5, 1}


def test_under_ten_answers_is_too_few_to_say():
    scores = {(f"a{i}", "ownership"): {1: 3} for i in range(9)}
    text = "\n".join(agreement.comparison_table([("x", scores, scores)], set(scores)))
    assert "| x | **all** | 9 | 9 | too few to say |" in text


@pytest.mark.parametrize("line", ["- ownership: ____", "- ownership: 6", "- ownership: 3?"])
def test_a_part_scored_answer_cannot_be_locked(line):
    path = common.OTHER_SCORER_SHEET
    path.write_text(path.read_text().replace("- ownership: 3", line, 1))
    with pytest.raises(Refused, match="a01 is not fully scored"):
        sheets.lock("second")
    assert not common.LOCKS.exists()


def test_the_owner_must_score_everything():
    write_sheet(common.SHEET, IDS[:99])
    with pytest.raises(Refused, match="2 scores"):
        sheets.lock("owner")


def test_nothing_is_compared_until_both_are_locked(tmp_path):
    out = tmp_path / "agreement.md"
    assert people.main(["lock", "owner"]) == 0
    assert people.main(["agreement", "--out", str(out)]) == 2
    assert not out.exists()
    assert people.main(["lock", "second"]) == 0
    assert people.main(["agreement", "--out", str(out)]) == 0
    # All 50 shared answers, holdout included: no AI is involved.
    assert "| second minus owner | **all** | 50 | 100 |" in out.read_text()
    assert sheets.read_locks()["agreement"]["answers"] == 50


def test_a_changed_sheet_is_refused_and_not_relocked(tmp_path):
    lock_both()
    write_sheet(common.OTHER_SCORER_SHEET, TUNING[:26])
    assert people.main(["agreement", "--out", str(tmp_path / "a.md")]) == 2
    assert people.main(["lock", "second"]) == 2


def test_ai_waits_for_the_peoples_agreement(tmp_path):
    lock_both()
    out = tmp_path / "ai.md"
    args = ["ai", "--baseline", str(saved_run(tmp_path / "run.json", ids=IDS)), "--out", str(out)]
    assert people.main(args) == 2
    assert not out.exists()
    assert people.main(["agreement", "--out", str(tmp_path / "a.md")]) == 0
    assert people.main(args) == 0
    text = out.read_text()
    # Holdout stays out unless asked for, for the person rows too.
    assert "| second minus owner | **all** | 25 | 50 |" in text
    assert "| baseline minus owner | **all** | 25 | 50 |" in text
    assert "| baseline minus second | specificity | 25 | 25 |" in text
    assert people.main(args + ["--include-holdout"]) == 0
    assert "| baseline minus owner | **all** | 50 | 100 |" in out.read_text()


def off(answer_id):
    return true_score(answer_id) + 1


def run_compare(tmp_path, *flags, baseline=off, baseline_ids=TUNING, spoiled=(), **candidate):
    compare_people(tmp_path)
    old = saved_run(tmp_path / "old.json", baseline, ids=baseline_ids)
    new = saved_run(tmp_path / "new.json", **{"rule": RULE, **candidate})
    for name, change in spoiled:
        spoil({"old": old, "new": new}[name], change)
    out = tmp_path / "compare.md"
    code = compare.main(["--baseline", str(old), "--candidate", str(new), "--out", str(out), *flags])
    return code, out.read_text() if out.exists() else ""


@pytest.mark.parametrize(
    "candidate, decision",
    [
        ({}, "adopt the candidate"),
        ({"latency": 1500}, "adopt the candidate"),
        ({"latency": 1501}, "keep the baseline"),
        ({"input_tokens": 5000}, "keep the baseline"),
        ({"score": worse}, "keep the baseline"),
        ({"ids": TUNING[:40]}, "cannot decide"),
        ({"ids": TUNING[:5]}, "cannot decide"),
        # Missing scores come before a broken limit.
        ({"ids": TUNING[:40], "latency": 5000}, "cannot decide"),
    ],
)
def test_the_saved_rule_decides(tmp_path, candidate, decision):
    code, text = run_compare(tmp_path, **candidate)
    assert code == 0
    assert f"**{decision}**" in text
    assert '"max_extra_p95_ms": 500' in text


def keep_every_run(record):
    pass


SHORT = "Answers with fewer usable runs than were asked for, over both options:"
BROKEN = "bad formats or invented quotes, so it can't be adopted"


@pytest.mark.parametrize(
    "name, change, decision, reason",
    [
        ("new", fail_two_runs, "cannot decide", f"{SHORT} 60."),
        ("old", fail_two_runs, "cannot decide", f"{SHORT} 60."),
        ("new", invent_a_quote, "keep the baseline", f"180 {BROKEN}"),
        ("new", break_the_format, "keep the baseline", f"1 {BROKEN}"),
    ],
)
def test_compare_checks_the_runs_as_the_gate_does(tmp_path, name, change, decision, reason):
    code, text = run_compare(tmp_path, spoiled=[(name, change)])
    assert code == 0
    assert f"**{decision}**" in text
    assert reason in text


def test_compare_counts_runs_that_never_happened(tmp_path):
    compare_people(tmp_path)
    old = saved_run(tmp_path / "old.json", off)
    new = saved_run(tmp_path / "new.json", rule=RULE)
    saved = json.loads(new.read_text())
    saved["results"] = [r for r in saved["results"] if r["repeat"] == 1]
    new.write_text(json.dumps(saved))
    out = tmp_path / "compare.md"
    assert compare.main(["--baseline", str(old), "--candidate", str(new), "--out", str(out)]) == 0
    assert "**cannot decide**" in out.read_text()
    assert f"{SHORT} 60." in out.read_text()


def test_missing_scores_come_before_broken_output(tmp_path):
    code, text = run_compare(tmp_path, ids=TUNING[:40], spoiled=[("new", invent_a_quote)])
    assert code == 0
    assert "**cannot decide**" in text
    assert BROKEN in text


@pytest.mark.parametrize(
    "spoiled_ids, decision", [(TUNING, "adopt the candidate"), (HOLDOUT, "keep the baseline")]
)
def test_the_final_choice_checks_holdout_runs_only(tmp_path, spoiled_ids, decision):
    def change(record):
        if record["id"] in spoiled_ids:
            invent_a_quote(record)

    code, text = run_compare(
        tmp_path, "--include-holdout", baseline_ids=IDS, ids=IDS,
        spoiled=[("old", keep_every_run), ("new", change)],
    )
    assert code == 0
    final = text.split("## Tuning answers")[0]
    assert f"**{decision}**, on the 40 holdout answers" in final
    assert SHORT not in final
    assert (BROKEN in final) == (spoiled_ids is HOLDOUT)


def only(ids, inside, outside):
    return lambda answer_id: inside(answer_id) if answer_id in ids else outside(answer_id)


def test_tuning_cannot_outvote_holdout(tmp_path):
    """The candidate is far better on 60 tuning answers and worse on 40 held out."""
    mixed = only(HOLDOUT, worse, true_score)
    code, text = run_compare(
        tmp_path, "--include-holdout", baseline=only(HOLDOUT, off, worse), baseline_ids=IDS,
        score=mixed, ids=IDS,
    )
    assert code == 0
    final, tuning = text.split("## Tuning answers")
    assert "**keep the baseline**, on the 40 holdout answers" in final
    assert "40 answers, worse" in final
    assert "60 answers, better" in tuning
    assert "**adopt" not in tuning
    # The people table is on the holdout answers that both scored.
    assert "| baseline minus owner | **all** | 25 | 50 |" in final


@pytest.mark.parametrize("held", ["baseline", "candidate"])
def test_the_final_choice_needs_holdout_from_both(tmp_path, held):
    ids = {"baseline": TUNING, "candidate": TUNING, held: IDS}
    found = run_compare(tmp_path, "--include-holdout", baseline_ids=ids["baseline"], ids=ids["candidate"])
    assert found == (2, "")


def test_worse_on_the_shared_answers_cannot_be_adopted(tmp_path):
    """Better over 60 answers, worse on the 25 that both people scored."""
    shared = TUNING[:25]
    code, text = run_compare(tmp_path, score=only(shared, worse, true_score), baseline=only(shared, off, worse))
    assert code == 0
    assert "**cannot decide**, on the 60 answers" in text
    assert "60 answers, better; 0 pairs lost" in text
    assert "25 answers, worse. If only that one" in text


def test_a_timeout_makes_cost_a_lower_bound(tmp_path):
    def evaluator(question, answer, profile):
        usage = {"model": MODEL, "input_tokens": None, "cached_tokens": None,
                 "output_tokens": None, "thought_tokens": None}
        logging.getLogger("app.services.gemini_client").info("ai_attempt", extra={"data": usage})
        raise TimeoutError

    item = {"id": "a01", "category": "behavioral", "question": "q", "answer": "a",
            "skills": SKILLS, "stage": "college"}
    records = run.score("tuning", [item], 1, evaluator, tmp_path / "run.json", MODEL)["results"]
    assert records[0]["usage_missing"] == 1
    assert "at least $0.0000" in "\n".join(cost.section({"v": {"model": MODEL, "records": records}}))


@pytest.mark.parametrize("extra", [{"usage_missing": 1}, {"attempts": 2}, {"input_tokens": 0}])
def test_cost_limit_is_unknown_with_missing_usage(tmp_path, extra):
    """The last two are files saved before missing usage was recorded."""
    code, text = run_compare(tmp_path, **extra)
    assert code == 0
    assert "| Extra dollars per 100 answers | token usage missing for some calls | at most 0.05 | unknown |" in text
    assert "**cannot decide**" in text


@pytest.mark.parametrize("split, ids", [("tuning", TUNING[:24] + HOLDOUT[:25]), ("holdout", TUNING[:25] + HOLDOUT[:24])])
def test_an_unfinished_second_sheet_cannot_be_locked(split, ids):
    write_sheet(common.OTHER_SCORER_SHEET, ids)
    with pytest.raises(Refused, match=f"24 of the 25 planned {split}"):
        sheets.lock("second")
    assert not common.LOCKS.exists()


@pytest.mark.parametrize(
    "extra",
    ["- ownership: 5", "- ownership: ____", "- confidence: 3", "## a01", "## a999"],
)
def test_unexpected_or_repeated_rows_are_refused(extra):
    path = common.OTHER_SCORER_SHEET
    path.write_text(path.read_text().replace("## a02", f"{extra}\n## a02", 1))
    with pytest.raises(Refused, match="repeated"):
        sheets.lock("second")
    with pytest.raises(Refused, match="repeated"):
        common.read_sheet(path)


@pytest.mark.parametrize("field", list(RULE))
@pytest.mark.parametrize("value", ["Infinity", "-Infinity", "NaN", "1e999"])
def test_a_rule_with_a_non_finite_number_is_refused(tmp_path, field, value):
    text = json.dumps({**RULE, field: 0}).replace(f'"{field}": 0', f'"{field}": {value}')
    path = tmp_path / "rule.json"
    path.write_text(text)
    with pytest.raises(Refused, match="finite|above 0"):
        rules.load_rule(path)
    with pytest.raises(Refused, match="finite|above 0"):
        rules.saved_rule([saved_run(tmp_path / "run.json", rule=json.loads(text))])


def test_no_comparison_without_a_rule_saved_by_the_run(tmp_path):
    assert run_compare(tmp_path, rule=None) == (2, "")


def test_no_comparison_before_the_locks(tmp_path):
    old, new = saved_run(tmp_path / "old.json"), saved_run(tmp_path / "new.json", rule=RULE)
    out = tmp_path / "compare.md"
    assert compare.main(["--baseline", str(old), "--candidate", str(new), "--out", str(out)]) == 2
    assert not out.exists()


@pytest.mark.parametrize("rule", [{}, {**RULE, "extra": 1}, {**RULE, "min_quality_gain": 0}, {**RULE, "max_extra_p95_ms": "1"}])
def test_a_bad_rule_is_refused(rule):
    with pytest.raises(Refused):
        rules.check_rule(rule)


def test_a_run_saves_its_rule_and_latency(tmp_path):
    def evaluator(question, answer, profile):
        return TurnEvaluation(
            dimensions=[{"name": s, "score": 3, "rationale": "r"} for s in question.rubric_focus],
            overall=3, notable_strengths=[], notable_gaps=["g"],
        )

    item = {"id": "a01", "category": "behavioral", "question": "q", "answer": "a",
            "skills": SKILLS, "stage": "college"}
    saved = run.score("tuning", [item], 1, evaluator, tmp_path / "run.json", "fake", RULE)
    assert saved["rule"] == RULE
    assert saved["results"][0]["latency_ms"] >= 0
