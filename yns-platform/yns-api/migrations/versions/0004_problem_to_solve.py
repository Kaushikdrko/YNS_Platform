"""The problem a student wants to solve, from onboarding.

Nullable, so the previous version of the API, which never names it, keeps working.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.career_profiles ADD COLUMN problem_to_solve text")


def downgrade() -> None:
    op.execute("ALTER TABLE public.career_profiles DROP COLUMN problem_to_solve")
