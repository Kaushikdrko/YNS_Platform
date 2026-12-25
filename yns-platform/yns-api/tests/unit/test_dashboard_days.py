import logging
from datetime import date, datetime, timedelta, timezone

from app.services import session_store, weekly_goals

# 8 pm on Thursday in Texas is already Friday in UTC.
THURSDAY_EVENING = datetime(2026, 1, 16, 2, 0, tzinfo=timezone.utc)


def test_days_follow_the_studentsbrowser_time_zone():
    zone = session_store.browser_time_zone("America/Chicago")

    assert session_store._local_date(THURSDAY_EVENING, zone) == date(2026, 1, 15)


def test_an_unknown_time_zone_falls_back_to_utc():
    for name in (None, "", "Nowhere/City", "../etc/passwd", "America", "x" * 500):
        assert session_store.browser_time_zone(name) is timezone.utc


def test_a_rejected_time_zone_is_logged_without_its_value(caplog):
    with caplog.at_level(logging.WARNING, logger="app"):
        session_store.browser_time_zone("")
        session_store.browser_time_zone("Private/Value")

    assert [record.message for record in caplog.records] == ["time_zone_rejected"]
    assert "Private" not in caplog.text


def test_the_weekly_goal_counts_the_students_own_week(monkeypatch):
    zone = session_store.browser_time_zone("America/Chicago")
    start, _end = session_store.current_week_bounds(zone)
    # Sunday evening before the week starts for the student, but Monday in UTC.
    sessions = [{"completed_at": start - timedelta(hours=1)}, {"completed_at": start}]
    monkeypatch.setattr(weekly_goals, "get_sessions_for_user", lambda _id: sessions)

    response = weekly_goals._build_response("student-1", 2, zone)

    assert (response["completed_sessions"], response["week_start"]) == (1, start)


def turn(*scores, answer="An answer"):
    return {
        "answer_text": answer,
        "evaluation": {"dimensions": [{"name": name, "score": score} for name, score in scores]},
    }


def test_the_focus_is_the_lowest_average_among_current_skills():
    turns = [
        turn(("specificity", 2), ("ownership", 4), ("leadership", 1)),
        turn(("specificity", 3), ("ownership", 4), ("leadership", 1)),
        turn(("problem_solving", 1)),
        turn(("ownership", 1), ("ownership", 1), answer=""),
    ]

    assert session_store._weakest_skill(turns) == ("specificity", 2.5, 2)


def test_too_few_scores_give_no_focus():
    assert session_store._weakest_skill([turn(("specificity", 1))]) is None
    assert session_store._weakest_skill([{"answer_text": "a", "evaluation": None}]) is None
