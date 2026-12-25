"""Report numbers on small cases worked out by hand, and quote and format checks."""

import json

import pytest

from evals import common, eval_settings, metrics, report

# A saved, synthetic evaluation and the made-up answer it scores.
ITEMS = {"x1": {"skills": ["ownership"], "answer": "I labelled the shelves by size."}}
SAVED = {
    "id": "x1",
    "repeat": 1,
    "quotes_removed": 0,
    "evaluation": {
        "dimensions": [{"name": "ownership", "score": 3, "rationale": "r", "quote": "labelled the shelves"}],
        "overall": 3,
        "notable_strengths": [],
        "notable_gaps": ["g"],
    },
}


def changed(**dimension):
    record = json.loads(json.dumps(SAVED))
    record["evaluation"]["dimensions"][0].update(dimension)
    return record


def test_quotes_and_format_of_saved_outputs():
    good = report.check_format([SAVED], ITEMS)
    assert (good["quotes"], good["bad_quote"], good["bad_format"]) == (1, [], [])
    assert report.check_format([changed(quote="I painted the shelves")], ITEMS)["bad_quote"] == ["x1"]
    assert report.check_format([changed(score=6)], ITEMS)["bad_format"] == ["x1"]
    assert report.check_format([changed(name="specificity")], ITEMS)["bad_format"] == ["x1"]
    assert report.check_format([{"id": "x1", "error": "AITimeoutError"}], ITEMS)["failed"] == 1


def test_agreement_measures():
    pairs = [(1, 1), (2, 3), (3, 3), (5, 3)]
    assert metrics.mean_absolute_difference(pairs) == 0.75  # (0+1+0+2)/4
    assert metrics.share_within_one(pairs) == 0.75
    # Observed (0+1+0+4)/4 = 1.25. Chance = mean a^2 + mean b^2 - 2 * mean a * mean b
    # = 9.75 + 7 - 2*2.75*2.5 = 3.
    assert metrics.weighted_kappa(pairs) == pytest.approx(1 - 1.25 / 3)
    assert metrics.weighted_kappa([(3, 3), (3, 3)]) is None


def test_stability():
    found = metrics.stability([[3, 3], [2, 4], [5]])
    assert found == {"n": 2, "identical": 0.5, "range": 1.0, "sd": 0.5}
    assert metrics.stability([[3]]) is None


def test_agreement_averages_runs():
    scores = {("a", "s"): {1: 3, 2: 5}, ("b", "s"): {1: 1, 2: 1}}
    found = report.agreement(scores, {("a", "s"): 3, ("b", "s"): 2})
    assert (found["answers"], found["scores"], found["mad"]) == (2, 2, 1.0)  # runs: 0.5 and 1.5


def test_style_difference_is_variant_minus_reference():
    items = {"p1:reference": {"style": "dialect"}, "p2:reference": {"style": "dialect"}}
    scores = {
        ("p1:reference", "s"): {1: 4, 2: 4},
        ("p1:variant", "s"): {1: 3, 2: 4},
        ("p2:reference", "s"): {1: 2},
        ("p2:variant", "s"): {1: 3},
    }
    found = report.style_differences(scores, items)["dialect"]
    assert found == {"pairs": 2, "scores": 2, "signed": 0.25, "absolute": 0.75}


@pytest.mark.parametrize(
    "count, new_score, verdict",
    [(12, 5, "worse"), (12, 3, "no clear difference"), (3, 5, "too few answers to say")],
)
def test_regression_verdict(count, new_score, verdict):
    keys = [(f"a{i}", "s") for i in range(count)]
    old = {key: {1: 3} for key in keys}
    new = {key: {1: new_score} for key in keys}
    found = report.regression(old, new, {key: 3 for key in keys}, 0.1)
    assert found["verdict"] == verdict
    assert found["change"] == new_score - 3


@pytest.mark.parametrize("further, verdict", [(1, "no clear difference"), (2, "worse")])
def test_regression_needs_the_minimum_change(further, verdict):
    """One score in each of the first ``further`` * 12 answers gets a point worse."""
    keys = [(f"a{i:02}", f"s{j}") for i in range(12) for j in range(20)]
    old = {key: {1: 3} for key in keys}
    new = {key: {1: 4 if int(key[1][1:]) < further else 3} for key in keys}
    found = report.regression(old, new, {key: 3 for key in keys}, 0.1)
    assert found["low"] > 0
    assert found["change"] == pytest.approx(further / 20)  # 0.05, then exactly 0.1
    assert found["verdict"] == verdict


def saved_run(path, ids, score, version="3", style_limit=None, minimum=0.1):
    skills = {item_id: item["skills"] for item_id, item in report.all_items().items()}
    records = [
        {
            "id": answer_id,
            "repeat": repeat,
            "evaluation": {
                "dimensions": [{"name": s, "score": score, "rationale": "r", "quote": None} for s in skills[answer_id]],
                "overall": score,
                "notable_strengths": [],
                "notable_gaps": ["g"],
            },
        }
        for answer_id in ids
        for repeat in (1, 2)
    ]
    run = {"set": "tuning", "prompt_version": version, "model": "fake", "prompt_fingerprint": "f",
           "date": "2027-01-01T00:00:00+00:00", "results": records,
           "style_limit": style_limit, "min_regression_change": minimum}
    path.write_text(json.dumps(run), encoding="utf-8")
    return path


def sheet(path, score, ids=None):
    lines = []
    for answer_id, skills in common.answer_skills().items():
        lines.append(f"## {answer_id}")
        lines += [f"- {s}: {score if ids is None or answer_id in ids else '____'}" for s in skills]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def test_holdout_is_dropped_by_id_unless_asked(tmp_path):
    held = sorted(common.holdout_ids())[0]
    open_id = common.load_items("tuning")[0]["id"]
    path = saved_run(tmp_path / "run.json", [held, open_id], 3)  # labelled "tuning"
    version = report.load_version([path], include_holdout=False)
    assert {record["id"] for record in version["records"]} == {open_id}
    assert version["dropped"] == 2
    assert len(report.load_version([path], include_holdout=True)["records"]) == 4
    with pytest.raises(ValueError):
        report.load_version([saved_run(tmp_path / "held.json", [held], 3)], include_holdout=False)


def test_report_compares_two_versions(tmp_path):
    ids = [item["id"] for item in common.load_items("tuning")]
    versions = {
        "baseline": report.load_version([saved_run(tmp_path / "old.json", ids, 3)], False),
        "candidate": report.load_version([saved_run(tmp_path / "new.json", ids, 5, "4")], False),
    }
    text = report.build_report(
        versions, sheet(tmp_path / "first.md", 3), sheet(tmp_path / "second.md", 4, ids[:10])
    )
    assert "one person's judgment" in text
    assert "Holdout results are not included" in text
    assert f"**worse**, on {len(ids)} answers" in text
    assert "second sheet vs first | 10 |" in text
    assert f"baseline vs owner, all scored | {len(ids)} |" in text


@pytest.mark.parametrize("set_name", ["tuning", "style"])
def test_no_report_before_the_first_sheet_is_complete(monkeypatch, tmp_path, set_name):
    ids = [item["id"] for item in common.load_items(set_name)]
    path = saved_run(tmp_path / "run.json", ids, 3, style_limit=0.5)
    monkeypatch.setattr(common, "SHEET", sheet(tmp_path / "first.md", 3, ids=[]))
    out = tmp_path / "report.md"
    assert report.main(["--baseline", str(path), "--out", str(out)]) == 2
    assert not out.exists()
    monkeypatch.setattr(common, "SHEET", sheet(tmp_path / "first.md", 3))
    assert report.main(["--baseline", str(path), "--out", str(out)]) == 0


@pytest.mark.parametrize("include, pairs, answers", [(False, "0 of", 1), (True, "0 of", 2)])
def test_holdout_stays_out_of_the_owners_consistency(tmp_path, include, pairs, answers):
    held = sorted(common.holdout_ids())[0]
    open_id = common.load_items("tuning")[0]["id"]
    path = saved_run(tmp_path / "run.json", [held, open_id], 3)
    text = report.build_report(
        {"baseline": report.load_version([path], include)},
        sheet(tmp_path / "first.md", 3),
        sheet(tmp_path / "second.md", 3, [held, open_id]),
        include,
    )
    skills = common.answer_skills()
    count = len(skills[open_id]) + (len(skills[held]) if include else 0)
    assert f"| second sheet vs first | {answers} | {count} |" in text
    assert f": {pairs} {count}." in text


def test_rescored_rows_cover_the_same_pairs(tmp_path):
    first_id, second_id = [item["id"] for item in common.load_items("tuning")[:2]]
    path = saved_run(tmp_path / "run.json", [first_id, second_id], 3)
    saved = json.loads(path.read_text())
    # One of the two runs of the second answer failed.
    saved["results"][-1] = {"id": second_id, "repeat": 2, "error": "AITimeoutError"}
    path.write_text(json.dumps(saved))
    text = report.build_report(
        {"baseline": report.load_version([path], False)},
        sheet(tmp_path / "first.md", 3),
        sheet(tmp_path / "second.md", 3, [first_id, second_id]),
    )
    skills = common.answer_skills()
    shared, rescored = len(skills[first_id]), len(skills[first_id]) + len(skills[second_id])
    assert f"| baseline vs owner, re-scored only | 1 | {shared} |" in text
    assert f"| second sheet vs first | 1 | {shared} |" in text
    assert f": {rescored - shared} of {rescored}." in text


def test_style_is_judged_by_the_saved_limit(monkeypatch, tmp_path):
    ids = [item["id"] for item in common.load_items("style")]
    path = saved_run(tmp_path / "style.json", ids, 3, style_limit=0.25)
    monkeypatch.setattr(eval_settings, "STYLE_LIMIT", None)
    text = report.build_report(
        {"baseline": report.load_version([path], False)}, sheet(tmp_path / "first.md", 3)
    )
    assert "| 0.00 | 0.25 | yes |" in text


@pytest.mark.parametrize("set_name, setting", [("style", "style_limit"), ("tuning", "minimum")])
def test_one_version_cannot_mix_saved_settings(tmp_path, set_name, setting):
    ids = [item["id"] for item in common.load_items(set_name)]
    paths = [
        saved_run(tmp_path / f"{value}.json", ids, 3, **{setting: value}) for value in (0.25, 0.5)
    ]
    with pytest.raises(ValueError, match="different"):
        report.load_version(paths, False)


def test_regression_uses_the_saved_minimum(monkeypatch, tmp_path):
    ids = [item["id"] for item in common.load_items("tuning")]
    versions = {
        name: report.load_version([saved_run(tmp_path / f"{name}.json", ids, score, minimum=3)], False)
        for name, score in (("baseline", 3), ("candidate", 5))
    }
    monkeypatch.setattr(eval_settings, "MIN_REGRESSION_CHANGE", 0.1)
    text = report.build_report(versions, sheet(tmp_path / "first.md", 3))
    assert "**no clear difference**" in text


@pytest.mark.parametrize(
    "spoil",
    [
        lambda e: e.update(overall=9),
        lambda e: e.update(notable_gaps=[]),
        lambda e: e["dimensions"].append({"name": "extra", "score": 3, "rationale": "r"}),
        lambda e: e["dimensions"].append(dict(e["dimensions"][0])),
        lambda e: e.update(dimensions=[]),
    ],
)
def test_a_partly_invalid_evaluation_gives_no_scores(spoil):
    record = json.loads(json.dumps(SAVED))
    spoil(record["evaluation"])
    assert report.scores_by_key([record], ITEMS) == {}
    assert report.check_format([record], ITEMS)["bad_format"] == ["x1"]
    assert report.scores_by_key([SAVED], ITEMS) == {("x1", "ownership"): {1: 3}}
