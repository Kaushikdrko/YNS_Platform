"""Demo mode takes sign-in tokens that nobody signed, so it must start nowhere else."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.config import Settings

API_DIR = Path(__file__).resolve().parents[2]
DATABASE = "postgresql+psycopg2://postgres:postgres@demo-db:5432/postgres"
REMOTE = "postgresql+psycopg2://postgres:postgres@10.0.0.5:5432/postgres"
EMULATOR = "FIREBASE_AUTH_EMULATOR_HOST"


@pytest.fixture(autouse=True)
def demo_environment(monkeypatch):
    for name in ("K_SERVICE", "PGHOST", "PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(EMULATOR, "demo-auth:9099")


def demo(**changes):
    return Settings(**{
        "demo_mode": True, "gcp_project_id": "demo-yns", "database_url": DATABASE,
        # A developer's .env may turn this on.
        "otp_bypass": False, **changes,
    })


def test_the_demo_starts_with_its_own_project_and_database():
    assert demo().demo_mode


@pytest.mark.parametrize("project", [
    "yns-interview-staging", "yns-interview-platform", "", "demo", "my-demo-yns", "Demo-yns",
])
def test_a_project_that_could_be_real_is_refused(project):
    with pytest.raises(RuntimeError, match="GCP_PROJECT_ID"):
        demo(gcp_project_id=project)


@pytest.mark.parametrize("url", [
    REMOTE,
    "",
    "not a url",
    "sqlite://",
    # The Cloud SQL proxy listens on this machine too, so localhost can be staging.
    "postgresql+psycopg2://postgres:postgres@127.0.0.1:5433/postgres",
    "postgresql+psycopg2://postgres:postgres@localhost:5432/postgres",
    "postgresql+psycopg2://postgres:postgres@demo-db.example.com/postgres",
    "postgresql+psycopg2://postgres:postgres@/postgres",
    # Each of these makes libpq connect somewhere other than the host in the URL.
    DATABASE + "?host=10.0.0.5",
    DATABASE + "?hostaddr=10.0.0.5",
    DATABASE + "?service=staging",
])
def test_a_database_that_is_not_the_demos_own_is_refused(url):
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        demo(database_url=url)


@pytest.mark.parametrize("name", ["PGHOSTADDR", "PGSERVICE"])
def test_a_variable_that_redirects_the_database_is_refused(monkeypatch, name):
    monkeypatch.setenv(name, "10.0.0.5")
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        demo()


def test_cloud_run_is_refused(monkeypatch):
    monkeypatch.setenv("K_SERVICE", "yns-api")
    with pytest.raises(RuntimeError, match="Cloud Run"):
        demo()


def test_the_demo_needs_the_emulator(monkeypatch):
    # Without it, sign-in would ask the real Firebase.
    monkeypatch.delenv(EMULATOR)
    with pytest.raises(RuntimeError, match=EMULATOR):
        demo()


@pytest.mark.parametrize("host", [
    "10.0.0.5:9099", "localhost:9099", "demo-auth:9100", "demo-auth.example.com:9099", " demo-auth:9099",
])
def test_any_other_emulator_is_refused(monkeypatch, host):
    monkeypatch.setenv(EMULATOR, host)
    with pytest.raises(RuntimeError, match=EMULATOR):
        demo()


@pytest.mark.parametrize("project", ["yns-interview-staging", "yns-interview-platform", "demo-yns"])
def test_the_emulator_is_refused_outside_demo_mode(project):
    with pytest.raises(RuntimeError, match=EMULATOR):
        demo(demo_mode=False, gcp_project_id=project)


def test_a_refusal_never_shows_the_database_password():
    with pytest.raises(RuntimeError) as refusal:
        demo(database_url="postgresql+psycopg2://postgres:hunter2@10.0.0.5/postgres")
    assert "hunter2" not in str(refusal.value)


def test_demo_mode_is_off_by_default(monkeypatch):
    monkeypatch.delenv(EMULATOR)
    assert not Settings().demo_mode


def start(module, **changes):
    """Import ``module`` in a process of its own, as uvicorn would."""
    environment = {
        "PATH": os.environ["PATH"],
        "DEMO_MODE": "true",
        "GCP_PROJECT_ID": "demo-yns",
        "DATABASE_URL": DATABASE,
        EMULATOR: "demo-auth:9099",
        **changes,
    }
    # A developer's .env must not decide the result.
    code = f"import dotenv; dotenv.load_dotenv = lambda *a, **k: False; import {module}"
    return subprocess.run(
        [sys.executable, "-c", code], cwd=API_DIR, env=environment, capture_output=True, text=True
    )


@pytest.mark.parametrize("module", ["app.main", "app.worker", "demo.api", "demo.worker"])
def test_the_api_and_the_worker_both_run_the_check(module):
    assert start(module).returncode == 0
    for change, reason in (
        ({"GCP_PROJECT_ID": "yns-interview-staging"}, "GCP_PROJECT_ID"),
        ({"DATABASE_URL": REMOTE}, "DATABASE_URL"),
        ({"K_SERVICE": "yns-api"}, "Cloud Run"),
        ({EMULATOR: "10.0.0.5:9099"}, EMULATOR),
        ({"DEMO_MODE": "false"}, EMULATOR),
    ):
        refused = start(module, **change)
        assert refused.returncode != 0 and reason in refused.stderr


@pytest.mark.parametrize("module", ["demo.api", "demo.worker"])
def test_the_demo_entry_points_are_refused_outside_demo_mode(module):
    refused = start(module, DEMO_MODE="false", **{EMULATOR: ""})
    assert refused.returncode != 0 and "DEMO_MODE" in refused.stderr
