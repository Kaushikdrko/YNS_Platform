from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from app.api.champion.domain import MAX_SESSION_SECONDS
from app.api.sessions import answers, follow_ups, scoring, service
from app.api.sessions.models import (
    AbandonSessionRequest,
    AbandonSessionResponse,
    AnswerSubmission,
    CreateSessionRequest,
    CreateSessionResponse,
    DashboardStatsResponse,
    FinishSessionRequest,
    FinishSessionResponse,
    FocusAreaResponse,
    FollowUpReply,
    NextStepRequest,
    NextStepResponse,
    SessionDetailResponse,
    SessionListResponse,
    SessionSummary,
    SessionTurnDetail,
    UnfinishedSessionResponse,
    WeeklyGoalResponse,
    WeeklyGoalUpdateRequest,
    WeeklyProgressResponse,
)
from app.dependencies import get_current_student
from app.services.session_store import (
    get_dashboard_stats_for_user,
    get_focus_area_for_user,
    get_sessions_for_user,
    get_turns_for_session,
    get_turns_for_sessions,
    get_unfinished_session,
    get_weekly_progress_for_user,
)
from app.services.weekly_goals import (
    get_weekly_goal_for_user,
    update_weekly_goal_for_user,
)

router = APIRouter()


def _session_matches_query(session: dict, turns: list[dict], query: str) -> bool:
    normalized_query = query.strip().lower()
    if not normalized_query:
        return True

    session_plan = session["session_plan"]
    searchable_values = [
        session.get("session_type") or "",
        session_plan.get("session_type") or "",
        (session_plan.get("session_type") or "").replace("_", " "),
    ]

    for question in session_plan.get("questions") or []:
        searchable_values.extend(
            [
                question.get("text") or "",
                question.get("intent") or "",
                " ".join(question.get("rubric_focus") or []),
            ]
        )

    for turn in turns:
        question = turn.get("question") or {}
        answer_text = str(turn.get("answer_text") or "")
        searchable_values.extend(
            [
                question.get("text") or "",
                answer_text,
            ]
        )
        if answer_text.strip():
            follow_up = turn.get("follow_up") or {}
            searchable_values.append(follow_up.get("question") or "")
            searchable_values.append(follow_up.get("reply_text") or "")
            evaluation = turn.get("evaluation") or {}
            searchable_values.extend(evaluation.get("notable_strengths") or [])
            searchable_values.extend(evaluation.get("notable_gaps") or [])

    return normalized_query in " ".join(searchable_values).lower()


def _turn_rating(turn: dict) -> float | None:
    if not str(turn.get("answer_text") or "").strip():
        return None

    evaluation = turn.get("evaluation")
    if not isinstance(evaluation, dict):
        return None

    rating = evaluation.get("overall")
    return rating if isinstance(rating, (int, float)) else None


def _parse_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value

    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    return None


def _session_duration_minutes(session: dict) -> int | None:
    start = _parse_datetime(session.get("started_at") or session.get("created_at"))
    end = _parse_datetime(session.get("completed_at"))

    if start is None or end is None or end < start:
        return None

    total_seconds = (end - start).total_seconds()
    if total_seconds > MAX_SESSION_SECONDS:
        # Left and resumed later, so the span is not time spent practicing.
        return None
    return max(1, round(total_seconds / 60)) if total_seconds > 0 else 0


def _session_summary(session: dict, turns: list[dict]) -> SessionSummary:
    ratings = [rating for rating in (_turn_rating(t) for t in turns) if rating is not None]
    session_plan = session["session_plan"]

    return SessionSummary(
        session_id=session["id"],
        session_type=session_plan.get("session_type") or session["session_type"],
        status=session["status"],
        created_at=session["created_at"],
        completed_at=session.get("completed_at"),
        question_count=len(session_plan["questions"]),
        answered_count=sum(1 for turn in turns if turn["answer_text"].strip()),
        average_rating=(sum(ratings) / len(ratings)) if ratings else None,
        duration_minutes=_session_duration_minutes(session),
    )


@router.get("/", response_model=SessionListResponse)
def list_sessions(
    q: str | None = Query(default=None, max_length=120),
    user_id: str = Depends(get_current_student),
):
    sessions = get_sessions_for_user(user_id)
    turns_by_session: dict[str, list[dict]] = {}
    for turn in get_turns_for_sessions([session["id"] for session in sessions]):
        turns_by_session.setdefault(turn["session_id"], []).append(turn)

    summaries = []
    for session in sessions:
        turns = turns_by_session.get(session["id"], [])
        if q and not _session_matches_query(session, turns, q):
            continue

        summaries.append(_session_summary(session, turns))

    return SessionListResponse(sessions=summaries)


@router.get("/stats", response_model=DashboardStatsResponse)
def get_dashboard_stats(
    time_zone: str | None = None,
    user_id: str = Depends(get_current_student),
):
    return DashboardStatsResponse(**get_dashboard_stats_for_user(user_id, time_zone))


@router.get("/weekly-progress", response_model=WeeklyProgressResponse)
def get_weekly_progress(
    time_zone: str | None = None,
    user_id: str = Depends(get_current_student),
):
    return WeeklyProgressResponse(items=get_weekly_progress_for_user(user_id, time_zone))


@router.get("/weekly-goal", response_model=WeeklyGoalResponse)
def get_weekly_goal(
    time_zone: str | None = None,
    user_id: str = Depends(get_current_student),
):
    return WeeklyGoalResponse(**get_weekly_goal_for_user(user_id, time_zone))


@router.put("/weekly-goal", response_model=WeeklyGoalResponse)
def update_weekly_goal(
    request: WeeklyGoalUpdateRequest,
    time_zone: str | None = None,
    user_id: str = Depends(get_current_student),
):
    try:
        return WeeklyGoalResponse(**update_weekly_goal_for_user(user_id, request.target_sessions, time_zone))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/focus-area", response_model=FocusAreaResponse)
def get_focus_area(user_id: str = Depends(get_current_student)):
    return FocusAreaResponse(**get_focus_area_for_user(user_id))


@router.get("/unfinished", response_model=UnfinishedSessionResponse)
def get_unfinished(user_id: str = Depends(get_current_student)):
    session = get_unfinished_session(user_id)
    if session is None:
        return UnfinishedSessionResponse(session=None)
    return UnfinishedSessionResponse(
        session=_session_summary(session, get_turns_for_session(session["id"]))
    )


@router.get("/{session_id}", response_model=SessionDetailResponse)
def get_session_detail(
    session_id: str,
    user_id: str = Depends(get_current_student),
):
    session = service.get_owned_session(session_id, user_id)

    return SessionDetailResponse(
        session_id=session["id"],
        session_type=session["session_plan"].get("session_type") or session["session_type"],
        started_at=session["started_at"],
        status=session["status"],
        created_at=session["created_at"],
        completed_at=session.get("completed_at"),
        session_plan=session["session_plan"],
        turns=get_turns_for_session(session_id),
    )


@router.post("/", response_model=CreateSessionResponse)
def create_session(
    body: CreateSessionRequest,
    idempotency_key: str | None = Header(default=None, min_length=1, max_length=200),
    user_id: str = Depends(get_current_student),
):
    session = service.create_session(user_id, body, idempotency_key)
    return CreateSessionResponse(session_id=session["id"], session_plan=session["session_plan"])


@router.post("/{session_id}/turns", response_model=SessionTurnDetail)
def submit_turn(
    session_id: str,
    body: AnswerSubmission,
    user_id: str = Depends(get_current_student),
):
    """Save an answer, or a skip when the text is blank. Makes no AI call."""
    service.get_owned_session(session_id, user_id)
    return answers.submit_answer(session_id, body)


@router.post("/{session_id}/turns/{turn_index}/follow-up", response_model=NextStepResponse)
def choose_next_step(
    session_id: str,
    turn_index: int,
    body: NextStepRequest,
    user_id: str = Depends(get_current_student),
):
    """Decide what follows a saved answer: one follow-up question, or moving on."""
    service.get_owned_session(session_id, user_id)
    turn, transition = follow_ups.choose_next_step(session_id, turn_index, body.answer_version)
    scoring.queue_answer(turn)
    return NextStepResponse(turn=turn, transition=transition)


@router.post("/{session_id}/turns/{turn_index}/follow-up/reply", response_model=SessionTurnDetail)
def reply_to_follow_up(
    session_id: str,
    turn_index: int,
    body: FollowUpReply,
    user_id: str = Depends(get_current_student),
):
    """Save a reply, or a skip when the text is blank. Makes no AI call."""
    service.get_owned_session(session_id, user_id)
    turn = follow_ups.save_reply(session_id, turn_index, body)
    scoring.queue_answer(turn)
    return turn


@router.post("/{session_id}/turns/{turn_index}/evaluate", response_model=SessionTurnDetail)
def evaluate_saved_turn(
    session_id: str,
    turn_index: int,
    user_id: str = Depends(get_current_student),
):
    """Score a saved answer. In queue mode the worker does that, so this only reads it."""
    return scoring.score_turn(service.get_owned_session(session_id, user_id), turn_index)


@router.post("/{session_id}/finish", response_model=FinishSessionResponse)
def finish_session(
    session_id: str,
    body: FinishSessionRequest | None = None,
    user_id: str = Depends(get_current_student),
):
    service.get_owned_session(session_id, user_id)
    finished = answers.finish_session(session_id, body.answer if body else None)
    scoring.queue_remaining_answers(session_id)
    return finished


@router.patch("/{session_id}", response_model=AbandonSessionResponse)
def abandon_session(
    session_id: str,
    body: AbandonSessionRequest,  # Only checked: abandoning is the one change allowed.
    user_id: str = Depends(get_current_student),
):
    service.get_owned_session(session_id, user_id)
    answers.abandon_session(session_id)
    return AbandonSessionResponse(success=True)
