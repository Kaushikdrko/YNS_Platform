"""An index for the history list, which pages through completed interviews.

In the list's own order, so a page stops after the rows it shows. Partial,
because nothing else lists sessions this way. docs/benchmarks/15b-indexes.md
compares the options.

Revision ID: 0011
Revises: 0010
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX interview_sessions_history_idx ON public.interview_sessions "
        "(user_id, created_at DESC, id DESC) WHERE status = 'completed'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX public.interview_sessions_history_idx")
