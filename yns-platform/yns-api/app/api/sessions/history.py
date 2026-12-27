"""The history list: one page of a student's completed interviews, newest first.

Pages continue after the last interview seen, by ``(created_at, id)``. Search and
the type filter run in the database, so no page loads the interviews before it.
"""

import base64
import uuid
from datetime import datetime, timezone
from typing import Any, NamedTuple

from sqlalchemy import func, select, text, tuple_

from app.database import SessionLocal
from app.models import InterviewSession
from app.services.session_store import _session_to_dict

# What Python's str.strip() removes, to tell a blank answer as the summary does.
_WHITESPACE = "".join(chr(code) for code in range(0x3001) if chr(code).isspace())

# Each field is matched on its own, as plain text, ignoring case. A follow-up (the
# latest one) and an evaluation count only if their answer isn't blank. The paths
# run in lax mode, so missing or wrongly typed JSON matches nothing. OFFSET 0 stops
# Postgres from reading every student's answers once instead of this interview's.
_MATCHES_SEARCH = """
(
    strpos(lower(interview_sessions.session_type), lower(:query)) > 0
    OR strpos(lower(interview_sessions.session_plan ->> 'session_type'), lower(:query)) > 0
    OR strpos(
        lower(replace(interview_sessions.session_plan ->> 'session_type', '_', ' ')),
        lower(:query)
    ) > 0
    OR EXISTS (
        SELECT 1
        FROM jsonb_path_query(interview_sessions.session_plan, '$.questions[*]') AS planned(question)
        WHERE strpos(lower(planned.question ->> 'text'), lower(:query)) > 0
            OR strpos(lower(planned.question ->> 'intent'), lower(:query)) > 0
            OR strpos(lower((
                SELECT string_agg(focus.skill #>> '{}', ' ' ORDER BY focus.position)
                FROM jsonb_path_query(planned.question, '$.rubric_focus[*]')
                    WITH ORDINALITY AS focus(skill, position)
            )), lower(:query)) > 0
    )
    OR EXISTS (
        SELECT 1
        FROM interview_turns AS turn
        WHERE turn.session_id = interview_sessions.id
            AND (
                strpos(lower(turn.question ->> 'text'), lower(:query)) > 0
                OR strpos(lower(turn.answer_text), lower(:query)) > 0
                OR btrim(turn.answer_text, :whitespace) <> '' AND (
                    EXISTS (
                        SELECT 1
                        FROM (
                            SELECT question, reply_text
                            FROM interview_follow_ups
                            WHERE turn_id = turn.id
                            ORDER BY sequence DESC
                            LIMIT 1
                        ) AS latest
                        WHERE strpos(lower(latest.question), lower(:query)) > 0
                            OR strpos(lower(latest.reply_text), lower(:query)) > 0
                    )
                    OR EXISTS (
                        SELECT 1
                        FROM jsonb_path_query(turn.evaluation, '$.notable_strengths[*]') AS note(value)
                        WHERE strpos(lower(note.value #>> '{}'), lower(:query)) > 0
                    )
                    OR EXISTS (
                        SELECT 1
                        FROM jsonb_path_query(turn.evaluation, '$.notable_gaps[*]') AS note(value)
                        WHERE strpos(lower(note.value #>> '{}'), lower(:query)) > 0
                    )
                )
            )
        OFFSET 0
    )
)
"""


class InvalidCursor(ValueError):
    pass


class Page(NamedTuple):
    sessions: list[dict[str, Any]]
    next_cursor: str | None


def _encode_cursor(session: InterviewSession) -> str:
    position = f"{session.created_at.isoformat()} {session.id}"
    return base64.urlsafe_b64encode(position.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        created_at, session_id = base64.urlsafe_b64decode(cursor).decode().split(" ")
        moment = datetime.fromisoformat(created_at)
        if moment.tzinfo is None:
            raise InvalidCursor
        # In UTC, because Postgres refuses some offsets that Python accepts.
        return moment.astimezone(timezone.utc), str(uuid.UUID(session_id))
    except (ValueError, OverflowError) as error:
        raise InvalidCursor from error


def get_history_page(
    user_id: str,
    *,
    limit: int,
    cursor: str | None = None,
    session_type: str | None = None,
    query: str | None = None,
) -> Page:
    """The student's completed interviews after ``cursor``. Raises InvalidCursor."""
    position = _decode_cursor(cursor) if cursor else None
    search = (query or "").strip()
    # Postgres text cannot hold a NUL, so nothing saved can contain one.
    if "\x00" in search:
        return Page([], None)

    statement = select(InterviewSession).where(
        InterviewSession.user_id == user_id, InterviewSession.status == "completed"
    )
    if position:
        statement = statement.where(
            tuple_(InterviewSession.created_at, InterviewSession.id) < position
        )
    if session_type:
        planned = InterviewSession.session_plan.op("->>")("session_type")
        shown = func.coalesce(func.nullif(planned, ""), InterviewSession.session_type)
        statement = statement.where(shown == session_type)
    if search:
        statement = statement.where(
            text(_MATCHES_SEARCH).bindparams(query=search, whitespace=_WHITESPACE)
        )
    statement = statement.order_by(
        InterviewSession.created_at.desc(), InterviewSession.id.desc()
    ).limit(limit + 1)  # One more, to know whether another page follows.

    with SessionLocal() as db:
        found = db.scalars(statement).all()
        page = found[:limit]
        return Page(
            [_session_to_dict(session) for session in page],
            _encode_cursor(page[-1]) if len(found) > limit else None,
        )
