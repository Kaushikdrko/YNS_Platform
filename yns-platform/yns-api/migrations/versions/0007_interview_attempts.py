"""Save revisions separately from the original interview turns.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.interview_attempts (
            id uuid DEFAULT gen_random_uuid() NOT NULL,
            turn_id uuid NOT NULL,
            answer_text text NOT NULL,
            evaluation_status text DEFAULT 'pending' NOT NULL,
            evaluation jsonb,
            evaluation_source jsonb,
            scoring_claimed_at timestamp with time zone,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT interview_attempts_pkey PRIMARY KEY (id),
            CONSTRAINT interview_attempts_turn_id_key UNIQUE (turn_id),
            CONSTRAINT interview_attempts_turn_id_fkey
                FOREIGN KEY (turn_id) REFERENCES public.interview_turns(id) ON DELETE CASCADE,
            CONSTRAINT interview_attempts_evaluation_status_check
                CHECK (evaluation_status IN ('pending', 'scored', 'failed'))
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE public.interview_attempts")
