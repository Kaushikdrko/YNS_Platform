"""Whether this process may run as the local demo (docker-compose.demo.yml).

The demo replaces Firebase with an emulator, whose tokens carry no signature, and
Gemini with canned replies. ``app.config`` runs ``check_demo_mode`` when it is imported, so
the API, the worker and every script refuse to start with an unsafe mix.
"""

import os

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

# Firebase treats these projects as having no live resources.
PROJECT_PREFIX = "demo-"
# The Compose service, a name that means nothing outside the demo's own network.
# localhost is refused, because the Cloud SQL proxy to staging listens there.
DATABASE_HOST = "demo-db"
EMULATOR_VARIABLE = "FIREBASE_AUTH_EMULATOR_HOST"
# Also a Compose service. Whoever runs the emulator decides who is signed in.
EMULATOR_HOST = "demo-auth:9099"


def demo_mode_requested() -> bool:
    return os.getenv("DEMO_MODE", "false").lower() == "true"


def check_demo_mode(demo_mode: bool, project_id: str, database_url: str) -> None:
    """Raise unless demo mode is off, with no emulator, or on and entirely local."""
    # Not stripped: the Admin SDK uses whatever is set, even a space.
    emulator = os.getenv(EMULATOR_VARIABLE)
    if not demo_mode:
        if emulator:
            raise RuntimeError(
                f"{EMULATOR_VARIABLE} makes sign-in accept unsigned tokens, so it is only "
                "allowed with DEMO_MODE=true. Unset it to start."
            )
        return
    if not project_id.startswith(PROJECT_PREFIX):
        raise RuntimeError(f"DEMO_MODE needs a GCP_PROJECT_ID that begins with {PROJECT_PREFIX}.")
    if os.getenv("K_SERVICE"):
        raise RuntimeError("DEMO_MODE is not allowed on Cloud Run.")
    if not _is_demo_database(database_url):
        # The URL is left out: it may hold a password.
        raise RuntimeError(
            f"DEMO_MODE needs a DATABASE_URL whose host is {DATABASE_HOST}, with no URL "
            "options, PGHOSTADDR or PGSERVICE."
        )
    if emulator != EMULATOR_HOST:
        raise RuntimeError(f"DEMO_MODE needs {EMULATOR_VARIABLE}={EMULATOR_HOST}.")


def fake_gemini_requested() -> bool:
    return os.getenv("FAKE_GEMINI", "false").lower() == "true"


def allows_fake_ai(demo_mode: bool) -> bool:
    """The one rule for where simulated AI replies may be used.

    The demo, and staging for the scaling tests. ``app.config`` refuses to start with
    FAKE_GEMINI on anywhere else.
    """
    return demo_mode or fake_gemini_requested()


def _is_demo_database(database_url: str) -> bool:
    try:
        url = make_url(database_url)
    except ArgumentError:
        return False
    # Any of these can send libpq to a different server than the URL's host.
    redirected = url.query or os.getenv("PGHOSTADDR") or os.getenv("PGSERVICE")
    return url.host == DATABASE_HOST and not redirected
