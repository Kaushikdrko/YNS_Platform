"""Answer versions, scoring status and session creation keys.

The server defaults keep the previous version of the API working: it inserts
turns, sessions and reports without naming these columns.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE public.interview_turns
            ADD COLUMN answer_version integer DEFAULT 1 NOT NULL
                CONSTRAINT interview_turns_answer_version_check CHECK (answer_version >= 1),
            ADD COLUMN evaluation_status text DEFAULT 'pending' NOT NULL
                CONSTRAINT interview_turns_evaluation_status_check
                CHECK (evaluation_status IN ('not_needed', 'pending', 'scored', 'failed'))
        """
    )
    op.execute(
        """
        ALTER TABLE public.interview_sessions
            ADD COLUMN creation_key text,
            ADD CONSTRAINT interview_sessions_user_id_creation_key_key
                UNIQUE (user_id, creation_key)
        """
    )
    op.execute(
        """
        ALTER TABLE public.session_reports
            ADD COLUMN unscored_turns jsonb DEFAULT '[]' NOT NULL
        """
    )
    # Every existing turn is now 'pending'. The old code stored a missing
    # evaluation as the JSON value null, which is not SQL NULL, so test for an
    # object.
    op.execute(
        r"""
        UPDATE public.interview_turns
        SET evaluation_status = CASE
            WHEN coalesce(answer_text, '') !~ '\S' THEN 'not_needed'
            ELSE 'scored'
        END
        WHERE coalesce(answer_text, '') !~ '\S'
           OR jsonb_typeof(evaluation) = 'object'
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE public.session_reports DROP COLUMN unscored_turns")
    op.execute("ALTER TABLE public.interview_sessions DROP COLUMN creation_key")
    op.execute(
        """
        ALTER TABLE public.interview_turns
            DROP COLUMN evaluation_status,
            DROP COLUMN answer_version
        """
    )
