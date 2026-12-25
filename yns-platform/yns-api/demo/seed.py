"""``python -m demo.seed``: migrations, the demo's accounts and one student's past interviews.

Safe to run again: the emulator forgets its accounts when it stops, and the database
may not have. The interviews are planned, scored and reported by the app's own code,
with simulated AI replies to the answers below. One more has feedback that was recorded
from the real AI by ``demo/record.py``.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, NamedTuple

from alembic import command
from alembic.config import Config
from firebase_admin import auth as firebase_auth
from sqlalchemy.orm import Session

from app.api.sessions.scoring import evaluation_provenance
from app.config import settings
from app.core.assistants.evaluator import evaluate_turn
from app.core.assistants.planner import plan_session
from app.core.assistants.reporter import generate_report
from app.core.schemas.session import FollowUp, SessionType
from app.core.schemas.student import PassionProfile, StudentProfile
from app.database import SessionLocal
from app.middleware.auth import get_firebase_app
from app.models import (
    AppUser,
    CareerProfile,
    InterviewFollowUp,
    InterviewSession,
    InterviewTurn,
    OnboardingStatus,
    SessionReport,
)
from app.services import gemini_client
from app.services.fake_gemini import FakeGemini
from demo.accounts import ACCOUNTS, PASSWORD, PRACTICED_STUDENT
from demo.setup import require_demo

RECORDING = Path(__file__).with_name("recorded_interview.json")
# yns-web/lib/demo.ts knows this ID, so that these pages don't say "simulated".
RECORDED_SESSION_ID = "00000000-0000-4000-8000-0000000000aa"
RECORDED_DAYS_AGO = 4

PROBLEM = "Families in my town miss out on benefits because the forms are confusing."


class Answer(NamedTuple):
    text: str  # blank if the question was skipped
    follow_up: FollowUp | None = None


class Interview(NamedTuple):
    days_ago: int
    session_type: SessionType
    minutes: int
    answers: list[Answer]


# Made up for this demo. Each interview is more concrete than the one before.
INTERVIEWS = [
    Interview(16, "behavioral", 11, [
        Answer("I volunteer at the library. I like helping people."),
        Answer(
            "Forms are confusing for a lot of families and that is a big problem.",
            FollowUp(kind="probe", question="What is one thing you did yourself?",
                     reply_text="I sat with my neighbor and read her form out loud."),
        ),
        Answer("We ran a help table and it went well."),
        Answer("Honestly I'm not sure."),
        Answer(""),
        Answer("I would like families to have less stress."),
    ]),
    Interview(8, "mixed", 14, [
        Answer("Every Saturday I run the help table at the library. We see about ten families."),
        Answer("My neighbor missed food benefits for six months because one box on the form was unclear."),
        Answer("A father came in after his application was refused. I called the office with him."),
        Answer("I built a checklist in a spreadsheet. It hides the questions a family can skip."),
        Answer("The first checklist was too long, so people gave up. I cut it from forty lines to twelve."),
        Answer("Fewer families would give up on help they already qualify for."),
    ]),
    Interview(1, "behavioral", 17, [
        Answer(
            "Last month I rewrote our checklist in Spanish because half of the families at the table speak it at "
            "home. I tested it with three parents before we printed it."
        ),
        Answer(
            "Families miss benefits because the forms assume you know the office's words. My neighbor lost six "
            "months of food support that way, and I read the refusal letter with her when it came."
        ),
        Answer(
            "When a father's application was refused, I called the office with him and wrote down each missing "
            "paper. He was approved two weeks later because we sent all of them at once."
        ),
        Answer(
            "My first checklist had forty lines and people gave up after the first page. I watched two parents "
            "use it, then cut it to twelve lines because most questions did not apply to them."
        ),
        Answer(
            "Another volunteer wanted to fill in the forms for people. I asked to try one Saturday each way, and "
            "we kept teaching because families came back able to do the next form alone."
        ),
        Answer(
            "In five years I want every family at our library to finish a form in one visit. I began with twelve "
            "lines because that is what a tired parent can read."
        ),
    ]),
]


def migrate(database_url: str) -> None:
    """Migrate this database, whatever MIGRATION_DATABASE_URL says."""
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    # migrations/env.py prefers this to the variable. The config file format escapes "%".
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(config, "head")


def seed_accounts() -> None:
    firebase = get_firebase_app()
    for account in ACCOUNTS:
        try:
            firebase_auth.get_user(account.uid, app=firebase)
        except firebase_auth.UserNotFoundError:
            firebase_auth.create_user(
                uid=account.uid, email=account.email, password=PASSWORD,
                display_name=account.name, email_verified=True, app=firebase,
            )


def seed_history(db: Session, now: datetime) -> bool:
    """False if the student is there already."""
    student = PRACTICED_STUDENT
    if db.get(AppUser, student.uid) is not None:
        return False
    started = now - timedelta(days=INTERVIEWS[0].days_ago + 1)
    db.add(AppUser(
        id=student.uid, email=student.email, name=student.name, user_type="college_student",
        onboarding_completed=True, created_at=started, updated_at=started,
    ))
    db.flush()
    db.add(CareerProfile(
        user_id=student.uid, target_field="Public health", major="Sociology",
        target_level="internship", skills=["Spanish", "Spreadsheets"], problem_to_solve=PROBLEM,
        created_at=started, updated_at=started,
    ))
    db.add(OnboardingStatus(
        user_id=student.uid, current_step="complete", completed_at=started,
        created_at=started, updated_at=started,
    ))
    profile = StudentProfile(
        student_id=student.uid, career_stage="college_student", target_role="Public health",
        target_level="internship", major="Sociology", interests=["Spanish", "Spreadsheets"],
        passion_profile=PassionProfile(problem_to_solve=PROBLEM),
    )
    for interview in INTERVIEWS:
        _add_interview(db, profile, interview, now)
    if not add_recording(db, now):
        print("There is no recorded feedback, so every past interview is simulated.")
    return True


def _add_interview(db: Session, profile: StudentProfile, interview: Interview, now: datetime) -> None:
    plan = plan_session(profile, interview.session_type)
    turns: list[dict[str, Any]] = []
    for index, (question, answer) in enumerate(zip(plan.questions, interview.answers, strict=True)):
        evaluation = None
        if answer.text:
            evaluation = evaluate_turn(
                question, answer.text, profile, follow_up=answer.follow_up
            ).model_dump()
        turns.append({
            "turn_index": index, "question": question.model_dump(), "answer_text": answer.text,
            "evaluation": evaluation,
            "follow_up": answer.follow_up.model_dump() if answer.follow_up else None,
            "source": evaluation_provenance(answer.follow_up),
        })
    report = generate_report({"session_plan": plan.model_dump()}, turns, profile)
    started = now - timedelta(days=interview.days_ago)
    _save_interview(
        db, InterviewSession(user_id=profile.student_id, session_plan=plan.model_dump()),
        turns, report.model_dump(), started, started + timedelta(minutes=interview.minutes),
    )


def add_recording(db: Session, now: datetime) -> bool:
    """Real feedback on made-up answers. False if nothing has been recorded."""
    if not RECORDING.exists():
        return False
    saved = json.loads(RECORDING.read_text())
    turns = [
        {**turn, "source": {"prompt_version": turn["prompt_version"], "model": saved["model"]}}
        for turn in saved["turns"]
    ]
    started = now - timedelta(days=RECORDED_DAYS_AGO)
    _save_interview(
        db, InterviewSession(
            id=RECORDED_SESSION_ID, user_id=PRACTICED_STUDENT.uid, session_plan=saved["session_plan"],
        ),
        turns, saved["report"], started, started + timedelta(minutes=13),
    )
    return True


def _save_interview(
    db: Session, session: InterviewSession, turns: list[dict[str, Any]], report: dict[str, Any],
    started: datetime, ended: datetime,
) -> None:
    session.session_type = session.session_plan["session_type"]
    session.status = "completed"
    session.started_at = session.created_at = started
    session.completed_at = ended
    db.add(session)
    db.flush()
    step = (ended - started) / len(turns)
    for turn in turns:
        at = started + step * (turn["turn_index"] + 1)
        scored = turn["evaluation"] is not None
        row = InterviewTurn(
            session_id=session.id, turn_index=turn["turn_index"], question=turn["question"],
            answer_text=turn["answer_text"], created_at=at, evaluation=turn["evaluation"],
            evaluation_status="scored" if scored else "not_needed",
            evaluation_source={**turn["source"], "answer_version": 1} if scored else None,
        )
        if turn["follow_up"]:
            row.follow_ups.append(InterviewFollowUp(sequence=1, created_at=at, replied_at=at, **turn["follow_up"]))
        db.add(row)
    db.add(SessionReport(session_id=session.id, generated_at=ended, **report))


def main() -> None:
    # Importing app.config above already refused any database but the demo's own.
    require_demo()
    migrate(settings.database_url)
    # Nobody is waiting for these replies, so they need no pretend delay.
    gemini_client._client = FakeGemini(time_scale=0)
    seed_accounts()
    with SessionLocal.begin() as db:
        added = seed_history(db, datetime.now(timezone.utc))
    print("Demo accounts ready." if added else "Demo accounts ready. The past interviews were there already.")


if __name__ == "__main__":
    main()
