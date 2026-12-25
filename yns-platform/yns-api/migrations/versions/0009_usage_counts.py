"""Count each student's uses of the actions with an hourly limit.

One row for each student and action. No foreign key to app_users: a student can
import a job posting during onboarding, before that row exists.

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.usage_counts (
            user_id uuid NOT NULL,
            action text NOT NULL,
            window_start timestamp with time zone NOT NULL,
            used integer NOT NULL,
            CONSTRAINT usage_counts_pkey PRIMARY KEY (user_id, action)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE public.usage_counts")
