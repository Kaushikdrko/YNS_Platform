"""The staging seed, against the local test database and a stand-in for Firebase."""

import json

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AppUser, CareerProfile, InterviewSession, InterviewTurn, UsageCount
from scripts import staging_seed

PROXY = "postgresql+psycopg2://app:SECRET@127.0.0.1:5433/yns"
OPTIONS = staging_seed.Options(students=4, finish=2, save=1, unscored=1)
PASSWORD = "not-a-real-password"


class Accounts:
    """Stands in for Firebase. ``limit`` is how many more accounts it will create."""

    def __init__(self, limit=1000):
        self.users = {}
        self.limit = limit

    def by_id(self, uid):
        return self.users.get(uid)

    def by_email(self, email):
        return next((user for user in self.users.values() if user.email == email), None)

    def create(self, who, password):
        assert password == PASSWORD and who.id not in self.users
        if self.limit == 0:
            raise RuntimeError(f"QUOTA_EXCEEDED {password}")
        self.limit -= 1
        self.users[who.id] = who

    def delete(self, uid):
        del self.users[uid]


@pytest.fixture
def run(database, tmp_path):
    said = []
    manifest = tmp_path / "seed.json"

    def seed(accounts, options=OPTIONS, apply=True):
        said.clear()
        staging_seed.seed(
            database, accounts, options, apply=apply, password=PASSWORD,
            manifest=manifest, say=said.append,
        )
        return "\n".join(said)

    seed.manifest, seed.said = manifest, said
    return seed


def _count(engine, model):
    with Session(engine) as db:
        return db.scalar(select(func.count()).select_from(model))


def _counts(engine):
    return [_count(engine, model) for model in (AppUser, CareerProfile, InterviewSession, InterviewTurn)]


@pytest.mark.parametrize(
    "project, address",
    [
        ("yns-interview-prod", PROXY),
        (staging_seed.PROJECT, ""),
        # yns-api/.env's local database.
        (staging_seed.PROJECT, "postgresql+psycopg2://app:SECRET@127.0.0.1:5434/yns"),
        (staging_seed.PROJECT, "postgresql+psycopg2://app:SECRET@10.0.0.5:5433/yns"),
        (staging_seed.PROJECT, PROXY + "?host=10.0.0.5"),
    ],
)
def test_anything_but_staging_is_refused_before_connecting(monkeypatch, project, address):
    for name in ("GCP_PROJECT_ID", "PGHOSTADDR", "PGSERVICE", "FIREBASE_AUTH_EMULATOR_HOST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", address)
    monkeypatch.setattr(staging_seed, "create_engine", lambda *_a, **_k: pytest.fail("connected"))

    with pytest.raises(SystemExit) as stopped:
        staging_seed.main(["seed", "--project", project, "--apply"])

    assert "SECRET" not in str(stopped.value)


@pytest.mark.parametrize(
    "name", ["GCP_PROJECT_ID", "PGHOSTADDR", "PGSERVICE", "FIREBASE_AUTH_EMULATOR_HOST"]
)
def test_the_environment_cannot_point_elsewhere(monkeypatch, name):
    for other in ("GCP_PROJECT_ID", "PGHOSTADDR", "PGSERVICE", "FIREBASE_AUTH_EMULATOR_HOST"):
        monkeypatch.delenv(other, raising=False)
    assert staging_seed.check_target(staging_seed.PROJECT, PROXY).port == 5433
    monkeypatch.setenv(name, "other")

    with pytest.raises(staging_seed.SeedError):
        staging_seed.check_target(staging_seed.PROJECT, PROXY)


def test_without_apply_nothing_is_written(database, run):
    accounts = Accounts()

    said = run(accounts, apply=False)

    assert "4 to create" in said and "Nothing was changed" in said
    assert not accounts.users and not run.manifest.exists()
    assert _counts(database) == [0, 0, 0, 0]


def test_a_second_run_adds_only_what_was_used(database, run):
    accounts = Accounts()
    run(accounts)
    first = json.loads(run.manifest.read_text())

    # 3 students practice, and 1 only opens their history. Each has 5 past interviews.
    assert _counts(database) == [4, 4, 3 * 3 + 20, 3 * (2 * 6 + 2) + 20 * 6]
    assert len(first["finish"]) == 6 and len(first["save"]) == 3
    assert first["browsers"] == [staging_seed.student(4).id]
    # One from each student before any student's second.
    assert len({user for user, _ in first["finish"][:3]}) == 3
    with Session(database) as db:
        texts = list(db.scalars(select(InterviewTurn.answer_text)))
        pending = db.scalar(select(func.count()).where(InterviewTurn.evaluation_status == "pending"))
    assert len(set(texts)) == len(texts) and pending == 6

    run(accounts)
    assert _counts(database)[2] == 29
    assert json.loads(run.manifest.read_text())["finish"] == first["finish"]

    used_user, used_session = first["finish"][0]
    with Session(database) as db:
        db.get(InterviewSession, used_session).status = "completed"
        db.commit()
    staging_seed.used_file(run.manifest).write_text(f"{used_session}\n")

    said = run(accounts)

    assert "Interviews to add: 1 to finish" in said and "0 drafts, 0 completed" in said
    assert used_session not in run.manifest.read_text()
    assert not staging_seed.used_file(run.manifest).exists()


def test_a_run_stopped_by_the_account_limit_carries_on(database, run):
    accounts = Accounts(limit=3)

    with pytest.raises(staging_seed.SeedError) as stopped:
        run(accounts)

    assert "after 3 of 4" in str(stopped.value) and PASSWORD not in str(stopped.value)
    assert _counts(database) == [0, 0, 0, 0]
    accounts.limit = 10

    said = run(accounts)

    assert "3 exist, 1 to create" in said and len(accounts.users) == 4
    assert PASSWORD not in said + run.manifest.read_text()


@pytest.mark.parametrize("where", ["firebase id", "firebase email", "database id", "database email"])
def test_an_id_or_address_of_someone_else_is_refused(database, run, where):
    accounts = Accounts()
    ours = staging_seed.student(2)
    other = staging_seed.student(999)
    taken = (
        staging_seed.Student(ours.id, "someone@example.com") if where.endswith("id")
        else staging_seed.Student(other.id, ours.email)
    )
    if where.startswith("firebase"):
        accounts.users[taken.id] = taken
    else:
        with Session(database) as db:
            db.add(AppUser(
                id=taken.id, email=taken.email, user_type="college_student",
                created_at=func.now(), updated_at=func.now(),
            ))
            db.commit()
    before = _counts(database)

    with pytest.raises(staging_seed.SeedError):
        run(accounts)
    with pytest.raises(staging_seed.SeedError):
        staging_seed.remove(database, accounts, apply=True, manifest=run.manifest, say=str)

    assert _counts(database) == before and len(accounts.users) == where.startswith("firebase")


def test_remove_deletes_only_what_belongs_to_these_students(database, run):
    other = staging_seed.Student(staging_seed.student(999).id, "real@example.com")
    accounts = Accounts()
    accounts.users[other.id] = other
    with Session(database) as db:
        db.add(AppUser(
            id=other.id, email=other.email, user_type="college_student",
            created_at=func.now(), updated_at=func.now(),
        ))
        db.flush()
        db.add(InterviewSession(
            user_id=other.id, session_type="behavioral", status="completed",
            session_plan={"questions": []}, started_at=func.now(), created_at=func.now(),
        ))
        db.commit()
    run(accounts)
    with Session(database) as db:
        db.add(UsageCount(
            user_id=staging_seed.student(1).id, action="resume", window_start=func.now(), used=1
        ))
        db.commit()
    said = []

    staging_seed.remove(database, accounts, apply=False, manifest=run.manifest, say=said.append)
    assert "4 Firebase accounts, 4 database users and their 29 interviews" in said[0]
    assert _count(database, AppUser) == 5 and len(accounts.users) == 5

    staging_seed.remove(database, accounts, apply=True, manifest=run.manifest, say=said.append)

    assert _counts(database) == [1, 0, 1, 0] and _count(database, UsageCount) == 0
    assert list(accounts.users) == [other.id]
    assert not run.manifest.exists()


def _add_user(engine, who):
    with Session(engine) as db:
        db.add(AppUser(
            id=who.id, email=who.email, user_type="college_student",
            created_at=func.now(), updated_at=func.now(),
        ))
        db.commit()


@pytest.mark.parametrize("apply", [False, True])
def test_a_database_whose_users_firebase_does_not_know_is_refused(database, run, apply):
    """The proxy's port could forward to another project's database."""
    for number in range(901, 908):
        _add_user(database, staging_seed.Student(staging_seed.student(number).id, f"u{number}@example.com"))
    accounts = Accounts()
    before = _counts(database)

    with pytest.raises(staging_seed.SeedError, match="does not know"):
        run(accounts, apply=apply)
    with pytest.raises(staging_seed.SeedError, match="does not know"):
        staging_seed.remove(database, accounts, apply=apply, manifest=run.manifest, say=str)

    assert _counts(database) == before and not accounts.users and not run.manifest.exists()


def test_one_known_user_is_enough_and_an_empty_database_is_said(database, run):
    accounts = Accounts()
    assert "no other users" in run(accounts, apply=False)

    for number in (901, 902):
        who = staging_seed.Student(staging_seed.student(number).id, f"u{number}@example.com")
        _add_user(database, who)
    accounts.users[who.id] = who

    assert "Nothing was changed" in run(accounts, apply=False)


def test_remove_takes_no_path():
    """It deletes the file, so the path is not the caller's to choose."""
    with pytest.raises(SystemExit):
        staging_seed.parse_options(
            ["remove", "--project", staging_seed.PROJECT, "--manifest", "somewhere"]
        )
