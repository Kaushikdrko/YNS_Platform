"""Follow-up questions through the API, from the saved answer to the report.

The database and the Gemini client are faked in conftest.py. Simultaneous requests
need Postgres: see tests/integration/test_follow_ups.py.
"""

import json
from types import SimpleNamespace

import pytest
from google.genai.errors import APIError

from app.api.sessions import follow_ups, scoring
from app.core.assistants import reporter
from app.core.prompts.evaluator_prompt import EVALUATOR_PROMPT_VERSION
from app.core.schemas.evaluation import TurnEvaluation
from app.database import SessionLocal
from app.models import InterviewTurn
from app.services import gemini_client
from app.services.ai_errors import AITimeoutError
from app.services.session_store import get_turn, get_turns_for_session, save_score

MARKER = "SYNTHETIC-STUDENT-MARKER-7f3a"
QUESTION = "Which part was yours?"


def post(client, session_id, path, body=None):
    return client.post(f"/api/sessions/{session_id}/{path}", json=body)


def submit(client, session_id, index, answer_text, base_version=0):
    body = {"turn_index": index, "answer_text": answer_text, "base_version": base_version}
    return post(client, session_id, "turns", body)


def ask(client, session_id, index=0, answer_version=1):
    return post(client, session_id, f"turns/{index}/follow-up", {"answer_version": answer_version})


def reply(client, session_id, reply_text, index=0, base_version=1):
    body = {"reply_text": reply_text, "base_version": base_version}
    return post(client, session_id, f"turns/{index}/follow-up/reply", body)


def finish(client, session_id):
    assert post(client, session_id, "finish").status_code == 200


def code(response):
    return response.status_code, response.json()["detail"]["code"]


@pytest.fixture
def probing(ai):
    ai.suggest = lambda: ("PROBE", QUESTION)
    return ai


@pytest.fixture
def opened(client, session_id, probing):
    """A session whose first answer has an open follow-up."""
    submit(client, session_id, 0, "We ran a food drive.")
    assert ask(client, session_id).json()["turn"]["follow_up"] is not None
    return session_id


# Choosing the next step


def test_a_follow_up_is_saved_and_returned_again_without_an_ai_call(client, session_id, probing):
    assert submit(client, session_id, 0, "We ran a food drive.").json()["follow_up"] is None

    first = ask(client, session_id)

    assert first.status_code == 200
    assert first.json()["transition"] is None
    assert first.json()["turn"]["follow_up"] == {
        "kind": "probe", "question": QUESTION, "reply_text": None
    }
    assert ask(client, session_id).json() == first.json()
    assert len(probing.asked) == 1
    # A refresh finds it too.
    detail = client.get(f"/api/sessions/{session_id}").json()
    assert detail["turns"] == [first.json()["turn"]]


def test_moving_on_gives_a_transition(client, session_id, ai):
    submit(client, session_id, 0, "An answer")

    moved_on = ask(client, session_id).json()

    assert (moved_on["turn"]["follow_up"], moved_on["transition"]) == (None, "On to the next one.")
    assert "Question 0?" in ai.asked[0] and "Question 1?" in ai.asked[0]
    assert "Question 2?" not in ai.asked[0]


@pytest.mark.parametrize(
    "error",
    [AITimeoutError(), APIError(429, {"error": {"message": MARKER}}), RuntimeError(MARKER)],
    ids=["timeout", "rate-limit", "bug"],
)
def test_an_interviewer_failure_moves_on_after_one_attempt(
    client, session_id, ai, queue, lines, error
):
    def fail():
        raise error

    ai.suggest = fail
    submit(client, session_id, 0, MARKER)

    response = ask(client, session_id)

    assert response.status_code == 200
    assert (response.json()["turn"]["follow_up"], response.json()["transition"]) == (None, None)
    assert len(ai.asked) == 1
    assert len(queue) == 1
    assert "interviewer_failed" in [line["event"] for line in lines()]
    assert MARKER not in json.dumps(lines())


def test_no_ai_call_is_made_when_a_follow_up_is_not_allowed(client, session_id, probing):
    submit(client, session_id, 0, "")
    submit(client, session_id, 1, "First")
    submit(client, session_id, 1, "Edited", 1)
    assert ask(client, session_id, 0).json()["transition"] is None
    assert ask(client, session_id, 1, 2).json()["turn"]["follow_up"] is None

    submit(client, session_id, 2, "Last")
    finish(client, session_id)
    assert ask(client, session_id, 2).json()["turn"]["follow_up"] is None
    assert probing.asked == []


def test_a_session_has_at_most_three_follow_ups(client, session_id, probing, database):
    four = [{"text": f"Question {number}?"} for number in range(4)]
    with SessionLocal() as db:
        session = db.get(follow_ups.InterviewSession, session_id)
        session.session_plan = {
            **session.session_plan,
            "questions": [{**session.session_plan["questions"][0], **text} for text in four],
        }
        db.commit()

    asked = []
    for index in range(4):
        # An open follow-up doesn't block the next answer.
        assert submit(client, session_id, index, "An answer").status_code == 200
        asked.append(ask(client, session_id, index).json()["turn"]["follow_up"] is not None)

    assert asked == [True, True, True, False]
    assert len(probing.asked) == 3


def test_a_scored_answer_is_not_asked_about(client, session_id, probing):
    submit(client, session_id, 0, "An answer")
    post(client, session_id, "turns/0/evaluate")

    assert ask(client, session_id).json()["turn"]["follow_up"] is None
    assert probing.asked == []


@pytest.mark.parametrize("change", ["edit", "next", "finish", "abandon"])
def test_a_change_during_the_ai_call_prevents_the_follow_up(client, session_id, ai, change):
    submit(client, session_id, 0, "First")
    writes = []

    def suggest():
        # SQLite would refuse these writes if a transaction were open.
        if change == "edit":
            writes.append(submit(client, session_id, 0, "Second", 1))
        elif change == "next":
            writes.append(submit(client, session_id, 1, "Next"))
        elif change == "finish":
            writes.append(post(client, session_id, "finish"))
        else:
            writes.append(client.patch(f"/api/sessions/{session_id}", json={"status": "abandoned"}))
        return "PROBE", QUESTION

    ai.suggest = suggest
    response = ask(client, session_id)

    (write,) = writes
    assert write.status_code == 200
    assert response.status_code == 200
    assert (response.json()["turn"]["follow_up"], response.json()["transition"]) == (None, None)
    assert response.json()["turn"]["answer_text"] == ("Second" if change == "edit" else "First")


def test_a_follow_up_saved_during_the_ai_call_is_the_one_returned(client, session_id, ai):
    submit(client, session_id, 0, "An answer")
    inner = []

    def suggest():
        if not inner:
            inner.append(None)
            ai_reply = ask(client, session_id)
            inner.append(ai_reply.json())
            return "REDIRECT", "A different question?"
        return "PROBE", QUESTION

    ai.suggest = suggest

    assert ask(client, session_id).json() == inner[1]
    assert inner[1]["turn"]["follow_up"]["question"] == QUESTION


def test_a_wrong_index_or_version_is_refused(client, session_id, probing):
    assert code(ask(client, session_id)) == (404, "turn_not_found")
    submit(client, session_id, 0, "First")
    current = submit(client, session_id, 0, "Second", 1).json()

    stale = ask(client, session_id)

    assert code(stale) == (409, "answer_conflict")
    assert stale.json()["detail"]["current"] == current
    assert ask(client, session_id, answer_version=0).status_code == 422
    assert probing.asked == []


# Replying


def test_a_reply_is_final_and_raises_the_version(client, opened):
    saved = reply(client, opened, " I called the shops.\x00 ")

    assert saved.status_code == 200
    turn = saved.json()
    assert (turn["answer_version"], turn["evaluation_status"]) == (2, "pending")
    assert turn["follow_up"]["reply_text"] == "I called the shops."
    assert reply(client, opened, "I called the shops.").json() == turn
    assert code(reply(client, opened, "Something else", base_version=2)) == (
        409, "follow_up_answered"
    )
    assert ask(client, opened).json()["turn"] == turn


def test_a_skip_is_final_and_keeps_the_version(client, opened):
    turn = reply(client, opened, "  ").json()

    assert (turn["answer_version"], turn["follow_up"]["reply_text"]) == (1, "")
    assert reply(client, opened, "").json() == turn
    assert code(reply(client, opened, "Late")) == (409, "follow_up_answered")


def test_a_reply_clears_a_score_of_the_answer_alone(client, opened):
    old_score = TurnEvaluation(dimensions=[], overall=3, notable_strengths=[], notable_gaps=["g"])
    save_score(
        get_turn(opened, 0), old_score.model_dump(),
        prompt_version=EVALUATOR_PROMPT_VERSION, model="test",
    )
    assert get_turn(opened, 0)["evaluation_status"] == "scored"

    turn = reply(client, opened, "I called the shops.").json()

    assert (turn["evaluation"], turn["evaluation_status"]) == (None, "pending")


def test_replies_that_are_refused(client, session_id, probing):
    assert code(reply(client, session_id, "A reply")) == (404, "turn_not_found")
    submit(client, session_id, 0, "An answer")
    assert code(reply(client, session_id, "A reply")) == (404, "follow_up_not_found")
    ask(client, session_id)
    assert code(reply(client, session_id, "A reply", base_version=2)) == (409, "answer_conflict")
    assert code(reply(client, session_id, "a" * 10_001)) == (422, "answer_too_long")
    assert get_turn(session_id, 0)["follow_up"]["reply_text"] is None


def test_a_finished_interview_takes_no_reply_but_accepts_a_retry(client, opened):
    submit(client, opened, 1, "Another answer")
    ask(client, opened, 1)
    reply(client, opened, "I called the shops.")
    finish(client, opened)

    assert reply(client, opened, "I called the shops.").status_code == 200
    assert code(reply(client, opened, "Too late", index=1)) == (409, "session_not_in_progress")


def test_the_main_answer_is_locked_once_a_follow_up_exists(client, opened):
    saved = get_turn(opened, 0)

    assert code(submit(client, opened, 0, "Changed", 1)) == (409, "answer_locked")
    changed = {"turn_index": 0, "answer_text": "Changed", "base_version": 1}
    assert code(post(client, opened, "finish", {"answer": changed})) == (409, "answer_locked")
    assert submit(client, opened, 0, "We ran a food drive.").status_code == 200
    assert get_turn(opened, 0) == saved


# Scoring the whole exchange


def test_scoring_is_queued_when_the_exchange_ends(client, session_id, queue, probing):
    def queued(version):
        return {"session_id": session_id, "turn_index": 0, "answer_version": version}

    submit(client, session_id, 0, "An answer")
    ask(client, session_id)
    ask(client, session_id)
    assert queue == []

    reply(client, session_id, "My reply")
    assert queue == [queued(2)]


def test_a_skipped_follow_up_is_queued_and_an_open_one_waits_for_the_finish(
    client, opened, queue
):
    submit(client, opened, 1, "Another answer")
    ask(client, opened, 1)
    reply(client, opened, "", index=1)
    assert [task["turn_index"] for task in queue] == [1]

    finish(client, opened)
    assert sorted(task["turn_index"] for task in queue) == [0, 1, 1]


@pytest.fixture
def scored(monkeypatch):
    """Fake scoring that quotes ``quote``. Holds every prompt."""
    fake = SimpleNamespace(quote=None, prompts=[])

    def call_gemini(*, contents, prompt_version, **_kwargs):
        fake.prompts.append((contents, prompt_version))
        dimension = {"name": "specificity", "score": 3, "rationale": "r", "quote": fake.quote}
        return {
            "dimensions": [dimension], "overall": 3,
            "notable_strengths": [], "notable_gaps": ["g"],
        }

    monkeypatch.setattr("app.core.assistants.evaluator.call_gemini", call_gemini)
    return fake


def source(session_id):
    with SessionLocal() as db:
        turn = db.query(InterviewTurn).filter_by(session_id=session_id, turn_index=0).one()
        return turn.evaluation_source


def test_the_evaluator_sees_the_reply_and_may_quote_it(client, opened, scored):
    reply(client, opened, "I called twelve shops.")
    scored.quote = "I called twelve shops"

    turn = post(client, opened, "turns/0/evaluate").json()

    assert turn["evaluation"]["dimensions"][0]["quote"] == "I called twelve shops"
    ((prompt, version),) = scored.prompts
    assert QUESTION in prompt and "I called twelve shops." in prompt
    assert version == source(opened)["prompt_version"] == f"{EVALUATOR_PROMPT_VERSION}-follow-up"
    # Reading it again checks the quote against the reply as well.
    detail = client.get(f"/api/sessions/{opened}").json()
    assert detail["turns"][0]["evaluation"] == turn["evaluation"]


@pytest.mark.parametrize("quote", ["ran a food drive. I called", QUESTION])
def test_a_quote_across_both_texts_or_from_the_question_is_removed(client, opened, scored, quote):
    reply(client, opened, "I called twelve shops.")
    scored.quote = quote

    turn = post(client, opened, "turns/0/evaluate").json()

    assert turn["evaluation"]["dimensions"][0]["quote"] is None


@pytest.mark.parametrize("skip", [True, False])
def test_a_skipped_or_open_follow_up_leaves_scoring_as_it_was(client, opened, scored, skip):
    if skip:
        reply(client, opened, "")
    else:
        finish(client, opened)

    post(client, opened, "turns/0/evaluate")

    ((prompt, version),) = scored.prompts
    assert QUESTION not in prompt
    assert version == source(opened)["prompt_version"] == EVALUATOR_PROMPT_VERSION


def test_late_evaluate_waits_for_the_open_follow_up(client, opened, scored):
    waiting = post(client, opened, "turns/0/evaluate")

    assert waiting.status_code == 200
    assert waiting.json()["evaluation_status"] == "pending"
    assert scored.prompts == []

    assert reply(client, opened, "I called the shops.").status_code == 200
    assert post(client, opened, "turns/0/evaluate").json()["evaluation_status"] == "scored"
    assert len(scored.prompts) == 1


def test_a_reply_during_scoring_drops_the_late_score(client, session_id, probing, monkeypatch):
    submit(client, session_id, 0, "An answer")
    writes = []

    def reply_while_scoring(*_args, **_kwargs):
        writes.append(ask(client, session_id))
        writes.append(reply(client, session_id, "I called the shops."))
        return TurnEvaluation(
            dimensions=[], overall=5, notable_strengths=[], notable_gaps=["g"]
        )

    monkeypatch.setattr(scoring, "evaluate_turn", reply_while_scoring)

    turn = post(client, session_id, "turns/0/evaluate").json()

    assert [write.status_code for write in writes] == [200, 200]
    assert (turn["answer_version"], turn["evaluation"]) == (2, None)
    assert turn["evaluation_status"] == "pending"


def test_the_report_sees_the_reply_and_may_quote_it(client, opened, monkeypatch):
    reply(client, opened, "I called twelve shops.")
    post(client, opened, "turns/0/evaluate")
    prompts = []

    def call_gemini(*, contents, **_kwargs):
        prompts.append(contents)
        point = {"text": "t", "question_id": 1}
        return {
            "overall": 3, "category_breakdown": [], "strengths": [],
            "growth_areas": [
                {**point, "quote": "I called twelve shops"},
                {**point, "quote": "food drive. I called"},
            ],
            "recommended_next_steps": ["One", "Two", "Three"],
        }

    monkeypatch.setattr(reporter, "call_gemini", call_gemini)
    profile = scoring.load_profile()

    report = reporter.generate_report({}, get_turns_for_session(opened), profile)

    assert QUESTION in prompts[0] and "I called twelve shops." in prompts[0]
    assert [point.quote for point in report.growth_areas] == ["I called twelve shops", None]


# Everything else that reads answers


def test_a_reply_can_be_searched_and_counts_as_one_answer(client, opened):
    reply(client, opened, "I called twelve bakeries.")
    finish(client, opened)

    for query in ("bakeries", "part was yours"):
        (found,) = client.get("/api/sessions/", params={"q": query}).json()["sessions"]
        assert found["answered_count"] == 1
    assert client.get("/api/sessions/stats").json()["questions_answered"] == 1


def test_the_interviewer_has_less_time_than_the_browser_waits():
    assert gemini_client.TASK_TIME_LIMITS["interviewer_reply"] == 6
