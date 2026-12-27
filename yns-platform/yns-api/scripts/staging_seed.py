"""Synthetic students on staging for the scaling tests (item 13).

Run from yns-api/, with the staging variables:

    .venv/bin/python -m dotenv -f ~/.yns-staging.env run -- \\
        .venv/bin/python -m scripts.staging_seed seed --project yns-interview-staging

Nothing is written without --apply. ``seed`` can be run again: it adds what is missing,
also the interviews that load runs have used up, and writes their IDs to a file for
scripts/staging_load.py. ``remove`` deletes these students and everything they own.

Every student has a fixed ID and an example.com address, so both commands find exactly
these and refuse if an ID or address belongs to someone else.
"""

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, NamedTuple

from sqlalchemy import Engine, create_engine, delete, func, select
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session

from scripts.load_test_api_provider import ANSWER
from scripts.load_test_api_scenario import (
    ANSWERS_BEFORE_SAVE, EVALUATION, PAST_INTERVIEWS, QUESTION, QUESTIONS,
)
from scripts.load_test_api_server import ignore_env_file

# Nothing from ``app`` is imported up here: it reads .env, which names another database.

PROJECT = "yns-interview-staging"
# The Cloud SQL proxy to staging. yns-api/.env uses another port.
PROXY_PORT = 5433
MAX_STUDENTS = 100
# Students who only open their history, so that it stays the same from run to run.
BROWSERS = 10
API_DIR = Path(__file__).resolve().parents[1]
MANIFEST = API_DIR / ".local-logs" / "staging-seed.json"
# Marks seeded scores: no model wrote them.
SOURCE = {"prompt_version": "synthetic", "model": "synthetic", "answer_version": 1}
# Old enough that seeded interviews don't count towards today's daily limit.
AGE = timedelta(days=2)


class SeedError(Exception):
    pass


class Student(NamedTuple):
    id: str
    email: str


class Options(NamedTuple):
    students: int = MAX_STUDENTS
    finish: int = 10
    save: int = 10
    unscored: int = 1


def student(number: int) -> Student:
    return Student(
        str(uuid.uuid5(uuid.NAMESPACE_URL, f"yns-staging-load/{number}")),
        f"yns-load-{number:03d}@example.com",
    )


def browsers_among(count: int) -> int:
    return min(BROWSERS, max(1, count // 10))


def check_target(project: str, database_url: str) -> URL:
    """Refuse anything but the staging project and the proxy to its database."""
    if project != PROJECT or os.getenv("GCP_PROJECT_ID", PROJECT) != PROJECT:
        raise SeedError(f"This only runs against the project {PROJECT}.")
    if os.getenv("FIREBASE_AUTH_EMULATOR_HOST"):
        raise SeedError("Unset FIREBASE_AUTH_EMULATOR_HOST.")
    try:
        url = make_url(database_url)
    except Exception:
        url = None
    if (
        url is None
        or url.host not in ("127.0.0.1", "localhost")
        or url.port != PROXY_PORT
        or url.query
        or os.getenv("PGHOSTADDR")
        or os.getenv("PGSERVICE")
    ):
        # The URL is left out: it holds a password.
        raise SeedError(
            f"DATABASE_URL must be the staging proxy: localhost port {PROXY_PORT}, "
            "with no URL options, PGHOSTADDR or PGSERVICE."
        )
    return url


class FirebaseAccounts:
    """The Admin SDK calls the seed makes. Tests use a stand-in with the same methods."""

    def __init__(self) -> None:
        from firebase_admin import auth

        from app.middleware.auth import get_firebase_app

        self._auth = auth
        self._app = get_firebase_app()

    def _find(self, lookup: Any, value: str) -> Student | None:
        try:
            user = lookup(value, app=self._app)
        except self._auth.UserNotFoundError:
            return None
        return Student(user.uid, user.email)

    def by_id(self, uid: str) -> Student | None:
        return self._find(self._auth.get_user, uid)

    def by_email(self, email: str) -> Student | None:
        return self._find(self._auth.get_user_by_email, email)

    def create(self, who: Student, password: str) -> None:
        self._auth.create_user(
            uid=who.id, email=who.email, password=password, email_verified=True, app=self._app
        )

    def delete(self, uid: str) -> None:
        self._auth.delete_user(uid, app=self._app)


def existing_accounts(accounts: Any, students: list[Student]) -> set[str]:
    """IDs that already have their account. Refuses an ID or address used by another."""
    found = set()
    for who in students:
        account = accounts.by_id(who.id)
        if account is None:
            if accounts.by_email(who.email) is not None:
                raise SeedError(f"{who.email} belongs to another Firebase account.")
            continue
        if account.email != who.email:
            raise SeedError(f"Firebase account {who.id} belongs to someone else.")
        found.add(who.id)
    return found


def existing_rows(db: Session, students: list[Student]) -> set[str]:
    """IDs that already have their user row. Refuses an ID or address used by another."""
    from app.models import AppUser

    expected = {who.id: who.email for who in students}
    rows = db.execute(
        select(AppUser.id, AppUser.email).where(
            AppUser.id.in_(expected) | AppUser.email.in_(expected.values())
        )
    )
    found = set()
    for user_id, email in rows:
        if expected.get(user_id) != email:
            raise SeedError(f"A database row with the ID or address of {email} belongs to someone else.")
        found.add(user_id)
    return found


def check_same_project(db: Session, accounts: Any, students: list[Student], say: Any) -> None:
    """Refuse a database whose users staging's Firebase does not know.

    The address only says which port the proxy is on, not which database it forwards to.
    """
    from app.models import AppUser

    others = list(db.scalars(
        select(AppUser.id)
        .where(AppUser.id.not_in([who.id for who in students]))
        .order_by(AppUser.created_at.desc(), AppUser.id)
        .limit(5)
    ))
    if not others:
        say("The database has no other users, so it can't be checked against Firebase.")
    elif not any(accounts.by_id(user_id) for user_id in others):
        raise SeedError(
            f"{PROJECT}'s Firebase does not know any of {len(others)} users in this database, "
            "so it may be another project's. Check which database the proxy forwards to."
        )


class Interviews(NamedTuple):
    """What a student has that a load run can still use."""

    finish: list[str]
    save: list[str]
    completed: int


def usable_interviews(db: Session, students: list[Student], unscored: int) -> dict[str, Interviews]:
    from app.models import InterviewSession, InterviewTurn

    found = {who.id: Interviews([], [], 0) for who in students}
    pending = func.count(InterviewTurn.id).filter(InterviewTurn.evaluation_status == "pending")
    rows = db.execute(
        select(
            InterviewSession.id, InterviewSession.user_id, InterviewSession.status,
            func.count(InterviewTurn.id), pending,
        )
        .outerjoin(InterviewTurn, InterviewTurn.session_id == InterviewSession.id)
        .where(InterviewSession.user_id.in_(found))
        .group_by(InterviewSession.id)
        .order_by(InterviewSession.id)
    )
    completed: dict[str, int] = {}
    for session_id, user_id, status, turns, waiting in rows:
        if status == "completed":
            completed[user_id] = completed.get(user_id, 0) + 1
        elif status == "in_progress" and turns == QUESTIONS and waiting == unscored:
            found[user_id].finish.append(session_id)
        elif status == "in_progress" and turns == ANSWERS_BEFORE_SAVE and waiting == 0:
            found[user_id].save.append(session_id)
    return {
        user_id: interviews._replace(completed=completed.get(user_id, 0))
        for user_id, interviews in found.items()
    }


class Missing(NamedTuple):
    who: Student
    finish: int
    save: int
    completed: int


def missing_interviews(
    students: list[Student], have: dict[str, Interviews], options: Options
) -> list[Missing]:
    practicing = len(students) - browsers_among(len(students))
    missing = []
    for index, who in enumerate(students):
        current = have[who.id]
        practices = index < practicing
        missing.append(Missing(
            who,
            max(0, options.finish - len(current.finish)) if practices else 0,
            max(0, options.save - len(current.save)) if practices else 0,
            max(0, PAST_INTERVIEWS - current.completed),
        ))
    return missing


def add_rows(db: Session, missing: list[Missing], new_users: list[Student], unscored: int) -> None:
    """Add the users and interviews in the caller's transaction."""
    from app.models import AppUser, CareerProfile, InterviewSession, InterviewTurn

    then = datetime.now(timezone.utc) - AGE
    dates = {"created_at": then, "updated_at": then}
    users: list[Any] = []
    careers: list[Any] = []
    sessions: list[Any] = []
    turns: list[Any] = []
    for who in new_users:
        users.append(AppUser(
            id=who.id, email=who.email, user_type="college_student",
            onboarding_completed=True, **dates,
        ))
        careers.append(CareerProfile(
            user_id=who.id, target_job_title="Engineer",
            problem_to_solve="New students have nowhere quiet to study.", **dates,
        ))

    def interview(user_id: str, status: str, answered: int, scored: int) -> None:
        session_id = str(uuid.uuid4())
        questions = [{**QUESTION, "id": f"q{number}"} for number in range(1, QUESTIONS + 1)]
        sessions.append(InterviewSession(
            id=session_id, user_id=user_id, session_type="behavioral", status=status,
            session_plan={"session_type": "behavioral", "questions": questions},
            started_at=then, created_at=then,
            completed_at=then if status == "completed" else None,
        ))
        for index in range(answered):
            is_scored = index < scored
            turns.append(InterviewTurn(
                session_id=session_id, turn_index=index, question=questions[index],
                # Different in every answer: the fake provider's delay depends on the text.
                answer_text=f"{ANSWER}This is answer {index + 1} of interview {session_id}.",
                answer_version=1, created_at=then,
                evaluation=EVALUATION if is_scored else None,
                evaluation_status="scored" if is_scored else "pending",
                evaluation_source=SOURCE if is_scored else None,
            ))

    for who, finish, save, completed in missing:
        for _ in range(finish):
            interview(who.id, "in_progress", QUESTIONS, QUESTIONS - unscored)
        for _ in range(save):
            interview(who.id, "in_progress", ANSWERS_BEFORE_SAVE, ANSWERS_BEFORE_SAVE)
        for _ in range(completed):
            interview(who.id, "completed", QUESTIONS, QUESTIONS)

    for rows in (users, careers, sessions, turns):
        db.add_all(rows)
        db.flush()


def write_manifest(path: Path, students: list[Student], have: dict[str, Interviews], unscored: int) -> None:
    browsers = students[len(students) - browsers_among(len(students)):]

    def pairs(kind: str) -> list[list[str]]:
        # One from each student in turn, so that a burst is as many students as possible.
        lists = [(who.id, getattr(have[who.id], kind)) for who in students]
        longest = max((len(ids) for _, ids in lists), default=0)
        return [[user, ids[row]] for row in range(longest) for user, ids in lists if row < len(ids)]

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "project": PROJECT,
        "students": [who._asdict() for who in students],
        "browsers": [who.id for who in browsers],
        "unscored": unscored,
        "finish": pairs("finish"),
        "save": pairs("save"),
    }))
    # The database now says what is unused, so the client's list starts again.
    used_file(path).unlink(missing_ok=True)


def used_file(manifest: Path) -> Path:
    """Where the client notes the interviews it has used."""
    return manifest.with_suffix(".used")


def seed(
    engine: Engine, accounts: Any, options: Options, *, apply: bool, password: str,
    manifest: Path, say: Any = print,
) -> None:
    students = [student(number) for number in range(1, options.students + 1)]
    with Session(engine) as db:
        rows = existing_rows(db, students)
        check_same_project(db, accounts, [student(n) for n in range(1, MAX_STUDENTS + 1)], say)
        have = usable_interviews(db, students, options.unscored)
    with_account = existing_accounts(accounts, students)
    missing = missing_interviews(students, have, options)
    new_accounts = [who for who in students if who.id not in with_account]
    new_users = [who for who in students if who.id not in rows]
    say(f"Students: {len(students)} ({browsers_among(len(students))} only open their history).")
    say(f"Firebase accounts: {len(with_account)} exist, {len(new_accounts)} to create.")
    say(f"Database users: {len(rows)} exist, {len(new_users)} to add.")
    say(
        f"Interviews to add: {sum(item.finish for item in missing)} to finish "
        f"({options.unscored} unscored answers each), {sum(item.save for item in missing)} drafts, "
        f"{sum(item.completed for item in missing)} completed."
    )
    if not apply:
        say("Nothing was changed. Add --apply to do it.")
        return
    if new_accounts and len(password) < 6:
        raise SeedError("Set LOAD_TEST_PASSWORD to 6 characters or more.")

    for number, who in enumerate(new_accounts):
        try:
            accounts.create(who, password)
        except Exception as error:
            # Only the type: a message could quote what was sent.
            raise SeedError(
                f"Firebase refused a new account ({type(error).__name__}) after {number} of "
                f"{len(new_accounts)}. Accounts are limited to 100 an hour for each IP address: "
                "run the same command again later."
            ) from None
        if (number + 1) % 20 == 0:
            say(f"  {number + 1} accounts created")
    with Session(engine) as db:
        add_rows(db, missing, new_users, options.unscored)
        db.commit()
        have = usable_interviews(db, students, options.unscored)
    write_manifest(manifest, students, have, options.unscored)
    say(f"Done. The interview IDs are in {manifest}")


def remove(engine: Engine, accounts: Any, *, apply: bool, manifest: Path, say: Any = print) -> None:
    from app.models import (
        AppUser, CareerProfile, InterviewSession, InterviewTurn, ReportJob, SessionReport, UsageCount,
    )

    students = [student(number) for number in range(1, MAX_STUDENTS + 1)]
    with Session(engine) as db:
        ids = existing_rows(db, students)
        check_same_project(db, accounts, students, say)
        sessions = list(db.scalars(select(InterviewSession.id).where(InterviewSession.user_id.in_(ids))))
    with_account = existing_accounts(accounts, students)
    say(f"To remove: {len(with_account)} Firebase accounts, {len(ids)} database users and "
        f"their {len(sessions)} interviews, with everything saved for them.")
    if not apply:
        say("Nothing was changed. Add --apply to do it.")
        return
    with Session(engine) as db:
        # Children first. Staging was never compared with the baseline, so don't count on cascades.
        mine = select(InterviewSession.id).where(InterviewSession.user_id.in_(ids))
        for model in (SessionReport, ReportJob, InterviewTurn):
            db.execute(delete(model).where(model.session_id.in_(mine)))
        for model in (InterviewSession, CareerProfile, UsageCount):
            db.execute(delete(model).where(model.user_id.in_(ids)))
        db.execute(delete(AppUser).where(AppUser.id.in_(ids)))
        db.commit()
    for uid in sorted(with_account):
        accounts.delete(uid)
    manifest.unlink(missing_ok=True)
    used_file(manifest).unlink(missing_ok=True)
    say("Removed.")


def parse_options(arguments: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    seeding = commands.add_parser("seed", help="add what is missing")
    removing = commands.add_parser("remove", help="delete the synthetic students")
    for command in (seeding, removing):
        command.add_argument("--project", required=True)
        command.add_argument("--apply", action="store_true", help="write; without it, only say what would be done")
    # Not for ``remove``, which deletes the file.
    seeding.add_argument("--manifest", type=Path, default=MANIFEST)
    defaults = Options()
    seeding.add_argument("--students", type=int, default=defaults.students)
    seeding.add_argument("--finish", type=int, default=defaults.finish)
    seeding.add_argument("--save", type=int, default=defaults.save)
    seeding.add_argument("--unscored", type=int, default=defaults.unscored)
    options = parser.parse_args(arguments)
    if options.command == "seed":
        if not 2 <= options.students <= MAX_STUDENTS:
            parser.error(f"--students must be from 2 to {MAX_STUDENTS}")
        if options.finish < 0 or options.save < 0 or not 0 <= options.unscored <= QUESTIONS:
            parser.error(f"--finish and --save can't be negative; --unscored is 0 to {QUESTIONS}")
    return options


def main(arguments: list[str] | None = None) -> None:
    options = parse_options(arguments)
    try:
        url = check_target(options.project, os.getenv("DATABASE_URL", ""))
        ignore_env_file()
        engine = create_engine(url, pool_pre_ping=True)
        try:
            accounts = FirebaseAccounts()
            if options.command == "remove":
                remove(engine, accounts, apply=options.apply, manifest=MANIFEST)
            else:
                seed(
                    engine, accounts,
                    Options(options.students, options.finish, options.save, options.unscored),
                    apply=options.apply, password=os.getenv("LOAD_TEST_PASSWORD", ""),
                    manifest=options.manifest,
                )
        finally:
            engine.dispose()
    except SeedError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
