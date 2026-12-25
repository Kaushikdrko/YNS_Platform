"""Remember what each creation key was used for.

A hash of the request's settings, so that a key sent again with different
settings is refused. NULL for rows saved before this, which are not compared.

Revision ID: 0010
Revises: 0009
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.interview_sessions ADD COLUMN creation_hash text")


def downgrade() -> None:
    op.execute("ALTER TABLE public.interview_sessions DROP COLUMN creation_hash")
