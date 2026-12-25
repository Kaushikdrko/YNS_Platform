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
