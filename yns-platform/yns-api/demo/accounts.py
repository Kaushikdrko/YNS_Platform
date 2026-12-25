"""The demo's synthetic people. They exist only in its own emulator and database."""

from typing import NamedTuple


class Account(NamedTuple):
    uid: str
    email: str
    name: str


# Public on purpose, and in the README.
PASSWORD = "demo-password"

NEW_STUDENT = Account("00000000-0000-4000-8000-000000000001", "new.student@example.com", "New Student")
PRACTICED_STUDENT = Account(
    "00000000-0000-4000-8000-000000000002", "practiced.student@example.com", "Sam Rivera"
)
CHAMPION = Account("00000000-0000-4000-8000-000000000003", "champion@example.com", "Demo Champion")
ACCOUNTS = (NEW_STUDENT, PRACTICED_STUDENT, CHAMPION)
