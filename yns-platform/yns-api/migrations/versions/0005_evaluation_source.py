"""The prompt version and model behind each evaluation.

Nullable, so old rows have none and the previous version of the API, which never
names the column, keeps working.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.interview_turns ADD COLUMN evaluation_source jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE public.interview_turns DROP COLUMN evaluation_source")
