"""The API must not start with the OTP bypass on outside staging."""

import pytest

from app.config import Settings


@pytest.mark.parametrize("project", ["yns-interview-platform", "some-other-project", ""])
def test_the_bypass_is_refused_outside_staging(project):
    with pytest.raises(RuntimeError, match="OTP_BYPASS"):
        Settings(gcp_project_id=project, otp_bypass=True)


def test_the_bypass_is_allowed_in_staging():
    assert Settings(gcp_project_id="yns-interview-staging", otp_bypass=True).otp_bypass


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
