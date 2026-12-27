"""Index the answered questions, for the champion student list.

The list counts every student's answers. With this index the count is an
index-only scan, which never reads the answer text. Its condition must stay the
same as the query's in app/api/champion/service.py.
docs/benchmarks/15b-champion-indexes.md has the plans and the write cost.

Revision ID: 0013
Revises: 0012
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX interview_turns_answered_idx ON public.interview_turns "
        "(session_id, created_at) WHERE NULLIF(BTRIM(answer_text), '') IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX public.interview_turns_answered_idx")
