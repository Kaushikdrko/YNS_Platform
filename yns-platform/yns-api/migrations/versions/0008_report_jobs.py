"""Add report jobs, and what the sweep needs to find work whose task was lost.

The previous API version keeps working beside this: every new column on an existing
table is nullable or has a default.

Revision ID: 0008
Revises: 0007
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.report_jobs (
            session_id uuid NOT NULL,
            status text DEFAULT 'pending' NOT NULL,
            claimed_at timestamp with time zone,
            queued_at timestamp with time zone,
            requeues integer DEFAULT 0 NOT NULL,
            error_code text,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            updated_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT report_jobs_pkey PRIMARY KEY (session_id),
            CONSTRAINT report_jobs_session_id_fkey
                FOREIGN KEY (session_id) REFERENCES public.interview_sessions(id) ON DELETE CASCADE,
            CONSTRAINT report_jobs_status_check CHECK (status IN ('pending', 'ready', 'failed'))
        )
        """
    )
    op.execute(
        """
        ALTER TABLE public.interview_turns
            ADD COLUMN scoring_claimed_at timestamp with time zone,
            ADD COLUMN scoring_queued_at timestamp with time zone,
            ADD COLUMN scoring_requeues integer DEFAULT 0 NOT NULL
        """
    )
    op.execute(
        """
        ALTER TABLE public.interview_attempts
            ADD COLUMN scoring_queued_at timestamp with time zone,
            ADD COLUMN scoring_requeues integer DEFAULT 0 NOT NULL
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE public.interview_attempts
            DROP COLUMN scoring_requeues,
            DROP COLUMN scoring_queued_at
        """
    )
    op.execute(
        """
        ALTER TABLE public.interview_turns
            DROP COLUMN scoring_requeues,
            DROP COLUMN scoring_queued_at,
            DROP COLUMN scoring_claimed_at
        """
    )
    op.execute("DROP TABLE public.report_jobs")
