"""Drop an index that the unique key on (session_id, turn_index) already covers.

Both start with session_id, so the same reads use the unique key's index, and
saving an answer has one index fewer to write. docs/benchmarks/15b-indexes.md
has the plans and the write cost.

Revision ID: 0012
Revises: 0011
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX public.interview_turns_session_id_idx")


def downgrade() -> None:
    op.execute(
        "CREATE INDEX interview_turns_session_id_idx ON public.interview_turns (session_id)"
    )
