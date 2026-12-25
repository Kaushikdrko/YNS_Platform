"""Follow-up questions, asked after a main answer.

Only adds a table, so the previous version of the API, which never names it,
keeps working.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The unique constraint starts with turn_id, so it also serves lookups by turn.
    op.execute(
        """
        CREATE TABLE public.interview_follow_ups (
            id uuid DEFAULT gen_random_uuid() NOT NULL,
            turn_id uuid NOT NULL,
            sequence integer NOT NULL,
            kind text NOT NULL,
            question text NOT NULL,
            reply_text text,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            replied_at timestamp with time zone,
            CONSTRAINT interview_follow_ups_pkey PRIMARY KEY (id),
            CONSTRAINT interview_follow_ups_turn_id_sequence_key UNIQUE (turn_id, sequence),
            CONSTRAINT interview_follow_ups_turn_id_fkey
                FOREIGN KEY (turn_id) REFERENCES public.interview_turns(id) ON DELETE CASCADE,
            CONSTRAINT interview_follow_ups_sequence_check CHECK (sequence >= 1),
            CONSTRAINT interview_follow_ups_kind_check CHECK (kind IN ('probe', 'redirect'))
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE public.interview_follow_ups")
