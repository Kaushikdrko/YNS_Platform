"""The interview tables on SQLite, for tests of real queries without Postgres."""

from sqlalchemy import Connection, text


def create_tables(connection: Connection) -> None:
    # Without the Postgres types and defaults, which SQLite cannot read.
    connection.execute(text(
        "create table interview_sessions (id text primary key, user_id text, session_type text,"
        " status text, session_plan json, started_at timestamp, completed_at timestamp,"
        " created_at timestamp, creation_key text)"
    ))
    connection.execute(text(
        "create table interview_turns (id text primary key, session_id text, turn_index int,"
        " question json, answer_text text, evaluation json, created_at timestamp,"
        " answer_version int default 1, evaluation_status text default 'pending',"
        " evaluation_source json)"
    ))
    connection.execute(text(
        "create table session_reports (session_id text primary key, overall int,"
        " category_breakdown json, strengths json, growth_areas json,"
        " recommended_next_steps json, generated_at timestamp, unscored_turns json)"
    ))
    connection.execute(text(
        "create table interview_follow_ups (id text primary key, turn_id text, sequence int,"
        " kind text, question text, reply_text text, created_at timestamp, replied_at timestamp)"
    ))
    connection.execute(text(
        "create table interview_attempts (id text primary key, turn_id text not null unique,"
        " answer_text text not null, evaluation_status text not null default 'pending',"
        " evaluation json, evaluation_source json, scoring_claimed_at timestamp,"
        " created_at timestamp not null default current_timestamp,"
        " foreign key (turn_id) references interview_turns (id) on delete cascade)"
    ))
