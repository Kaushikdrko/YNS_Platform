from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.attempts import service
from app.api.attempts.models import Attempt, AttemptList, SaveAttempt
from app.api.sessions.service import get_owned_session
from app.dependencies import get_current_student

router = APIRouter()


@router.get("/{session_id}/attempts", response_model=AttemptList)
def list_attempts(session_id: UUID, user_id: str = Depends(get_current_student)):
    session = get_owned_session(str(session_id), user_id)
    return AttemptList(attempts=service.list_attempts(session["id"]))


@router.post("/{session_id}/turns/{turn_index}/attempts", response_model=Attempt)
def save_attempt(
    session_id: UUID, turn_index: int, body: SaveAttempt,
    user_id: str = Depends(get_current_student),
):
    session = get_owned_session(str(session_id), user_id)
    return service.save_attempt(session, turn_index, body.answer_text)


@router.post("/{session_id}/turns/{turn_index}/attempts/score", response_model=Attempt)
def retry_scoring(session_id: UUID, turn_index: int, user_id: str = Depends(get_current_student)):
    session = get_owned_session(str(session_id), user_id)
    return service.retry_scoring(session, turn_index)
