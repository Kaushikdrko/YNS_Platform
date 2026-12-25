"""Baseline: the schema before any numbered migration.

0001_baseline.sql is a frozen copy. docs/cloudsql-schema.sql has moved on since.
It has not been compared with the live database. A database that already has these tables must be marked with
``alembic stamp 0001``, not upgraded from empty.

Revision ID: 0001
Revises:
"""

from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(Path(__file__).with_suffix(".sql").read_text())


def downgrade() -> None:
    raise NotImplementedError("Undoing the baseline would drop every table.")
