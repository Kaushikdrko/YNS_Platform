"""The API and the worker must not start with a staging-only setting on elsewhere."""

import pytest

from app.config import Settings


@pytest.mark.parametrize("project", ["yns-interview-platform", "some-other-project", ""])
def test_the_bypass_is_refused_outside_staging(project):
    with pytest.raises(RuntimeError, match="OTP_BYPASS"):
        Settings(gcp_project_id=project, otp_bypass=True)


def test_the_bypass_is_allowed_in_staging():
    assert Settings(gcp_project_id="yns-interview-staging", otp_bypass=True).otp_bypass


STAGING = {
    "gcp_project_id": "yns-interview-staging", "gemini_model": "simulated",
    # A developer's .env may turn this on.
    "otp_bypass": False,
}


@pytest.mark.parametrize("name", ["fake_gemini", "worker_exit_after_claim"])
def test_the_scaling_test_settings_are_refused_outside_staging(name, monkeypatch):
    monkeypatch.setenv("GCP_PROJECT_ID", "yns-interview-staging")
    assert not getattr(Settings(), name)
    assert getattr(Settings(**{**STAGING, name: True}), name)
    for project in ("yns-interview-platform", "yns-interview-staging-2", "demo-yns", ""):
        with pytest.raises(RuntimeError, match=name.upper()):
            Settings(**{**STAGING, name: True, "gcp_project_id": project})


@pytest.mark.parametrize("name", ["fake_gemini", "worker_exit_after_claim"])
def test_the_scaling_test_settings_need_a_project_that_was_set(name, monkeypatch):
    monkeypatch.delenv("GCP_PROJECT_ID", raising=False)
    with pytest.raises(RuntimeError, match="GCP_PROJECT_ID"):
        Settings(**{**STAGING, name: True})


@pytest.mark.parametrize("model", ["gemini-3.5-flash-lite", "", "Simulated"])
def test_simulated_scores_cannot_be_saved_as_a_real_models(model, monkeypatch):
    monkeypatch.setenv("GCP_PROJECT_ID", "yns-interview-staging")
    with pytest.raises(RuntimeError, match="GEMINI_MODEL"):
        Settings(**{**STAGING, "fake_gemini": True, "gemini_model": model})


def test_production_starts_with_the_bypass_off():
    assert not Settings(gcp_project_id="yns-interview-platform", otp_bypass=False).otp_bypass


@pytest.mark.parametrize("name", [
    "gemini_max_concurrent", "job_import_hourly_limit", "resume_hourly_limit", "db_pool_size",
])
@pytest.mark.parametrize("value", [0, -1])
def test_a_limit_below_one_is_refused(name, value):
    with pytest.raises(RuntimeError, match=name.upper()):
        Settings(**{name: value})


def test_the_limits_start_at_the_planned_values():
    settings = Settings()
    assert (settings.gemini_max_concurrent, settings.job_import_hourly_limit,
            settings.resume_hourly_limit) == (20, 20, 10)
    # SQLAlchemy's own defaults.
    assert (settings.db_pool_size, settings.db_max_overflow) == (5, 10)
    assert Settings(db_max_overflow=0).db_max_overflow == 0
    with pytest.raises(RuntimeError, match="DB_MAX_OVERFLOW"):
        Settings(db_max_overflow=-1)
