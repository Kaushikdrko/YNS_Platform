"""Indexes the models declare and the schema lacked.

IF NOT EXISTS because an index may have been added to a live database by hand.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_job_postings_user_id ON public.job_postings (user_id)"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_resumes_user_id ON public.resumes (user_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS public.ix_resumes_user_id")
    op.execute("DROP INDEX IF EXISTS public.ix_job_postings_user_id")
