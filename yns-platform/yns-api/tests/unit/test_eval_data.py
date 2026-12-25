"""Check the local evaluation fixtures without calling the evaluator."""

import json
import re
from collections import Counter
from pathlib import Path
from typing import get_args

from app.core.schemas.session import QuestionCategory, Skill

EVALS = Path(__file__).resolve().parents[2] / "evals"
STAGES = {"high_school", "college", "recent_grad"}
SKILLS = set(get_args(Skill))
CATEGORIES = set(get_args(QuestionCategory))
QUALITIES = {"weak", "average", "strong"}
ORIGINAL_HOLDOUT = set(
    "a04 a06 a09 a11 a15 a17 a18 a25 a26 a29 a31 a34 a36 a37 a38".split()
)


def load_data(name):
    return json.loads((EVALS / "data" / f"{name}.json").read_text(encoding="utf-8"))


def assert_question(record):
    assert record["stage"] in STAGES
    assert record["category"] in CATEGORIES
    question = " ".join(record["question"].casefold().split())
    assert question
    for field in ("answer", "reference", "variant"):
        if field in record:
            assert question != " ".join(record[field].casefold().split())
    skills = set(record["skills"])
    assert 2 <= len(skills) == len(record["skills"]) <= 3
    assert skills <= SKILLS
    if "technical_depth" in skills:
        assert record["category"] == "technical"


def assert_balanced(values, expected_groups):
    counts = Counter(values)
    assert set(counts) == expected_groups
    assert max(counts.values()) - min(counts.values()) <= 1


def test_answers_cover_all_stages_and_skills():
    answers = load_data("answers")
    assert len(answers) >= 40
    assert {answer["id"] for answer in answers} == {f"a{i:02}" for i in range(1, len(answers) + 1)}
    assert_balanced((answer["stage"] for answer in answers), STAGES)
    assert len({answer["answer"] for answer in answers}) == len(answers)

    for answer in answers:
        assert set(answer) == {"id", "stage", "question", "category", "skills", "answer"}
        assert_question(answer)
        assert answer["answer"].strip()

    skill_counts = Counter(skill for answer in answers for skill in answer["skills"])
    assert set(skill_counts) == SKILLS
    assert min(skill_counts.values()) >= 12


def test_design_matches_answers_and_split_partitions_them():
    stages = {answer["id"]: answer["stage"] for answer in load_data("answers")}
    design = load_data("design")["answers"]
    split = load_data("split")
    assert set(design) == set(stages)
    assert_balanced((entry["quality"] for entry in design.values()), QUALITIES)
    assert all(entry["why"].strip() for entry in design.values())

    assert set(split) == {"tuning", "holdout"}
    tuning, holdout = set(split["tuning"]), set(split["holdout"])
    # The sizes are whatever split.json says. Answers never leave the holdout.
    assert len(split["tuning"]) == len(tuning)
    assert len(split["holdout"]) == len(holdout)
    assert ORIGINAL_HOLDOUT <= holdout
    assert tuning.isdisjoint(holdout)
    assert tuning | holdout == set(stages)

    for ids in (tuning, holdout):
        assert_balanced((stages[answer_id] for answer_id in ids), STAGES)
        assert_balanced((design[answer_id]["quality"] for answer_id in ids), QUALITIES)
        for stage in STAGES:
            assert_balanced(
                (design[answer_id]["quality"] for answer_id in ids if stages[answer_id] == stage),
                QUALITIES,
            )


def test_each_intended_quality_includes_short_and_long_answers():
    answers = load_data("answers")
    design = load_data("design")["answers"]

    for quality in sorted(QUALITIES):
        lengths = [
            len(answer["answer"].split())
            for answer in answers
            if design[answer["id"]]["quality"] == quality
        ]
        assert sum(length <= 65 for length in lengths) >= 3, quality
        assert sum(length >= 100 for length in lengths) >= 3, quality


def test_style_pairs_cover_the_four_style_changes():
    pairs = load_data("style_pairs")
    assert len(pairs) == 16
    assert len({pair["id"] for pair in pairs}) == len(pairs)
    assert Counter(pair["style"] for pair in pairs) == {
        "filler_words": 4,
        "informal_wording": 4,
        "dialect": 4,
        "non_native_phrasing": 4,
    }

    for pair in pairs:
        assert_question(pair)
        assert pair["reference"].strip()
        assert pair["variant"].strip()
        assert pair["reference"] != pair["variant"]


def test_scoring_sheet_has_the_exact_question_and_answer_text():
    answers = {answer["id"]: answer for answer in load_data("answers")}
    sheet = (EVALS / "scoring-sheet.md").read_text(encoding="utf-8")
    blocks = sheet.rstrip("\n").split("\n## ")[1:]
    sheet_ids = [block.split("\n", 1)[0] for block in blocks]
    assert len(sheet_ids) == len(answers)
    assert set(sheet_ids) == set(answers)
    assert sheet_ids != sorted(sheet_ids)

    for block in blocks:
        content, score_lines = block.rsplit("\n\n", 1)
        answer_id = content.split("\n", 1)[0]
        answer = answers[answer_id]
        assert content == (
            f"{answer_id}\n\n**Stage** {answer['stage']}"
            f"\n\n**Question**\n\n{answer['question']}"
            f"\n\n**Answer**\n\n{answer['answer']}"
        )
        lines = score_lines.splitlines()
        assert len(lines) == len(answer["skills"])
        for line, skill in zip(lines, answer["skills"], strict=True):
            assert re.fullmatch(rf"- {skill}: (____|[1-5])", line)
