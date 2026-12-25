"""The bulk load of scripts/measure_db_seed.py against the migrated schema."""

from datetime import datetime, timezone

from sqlalchemy import text

from scripts import measure_db_seed as seed

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
SIZE = seed.Size("tiny", students=5, interviews=2, heavy_interviews=4)


def test_load_copies_every_row(database):
    expected = {table: [] for table in seed.TABLES}
    for batch in seed.Dataset(SIZE, 1, NOW).batches():
        for table, rows in batch.items():
            expected[table].extend(dict(zip(seed.COLUMNS[table], row)) for row in rows)

    connection = database.raw_connection()
    try:
        counts = seed.load(connection, seed.Dataset(SIZE, 1, NOW))
    finally:
        connection.close()

    assert counts["app_users"] == 5
    assert counts["interview_sessions"] == 4 * 2 + 4
    assert counts["interview_turns"] == 12 * seed.QUESTIONS_PER_INTERVIEW
    with database.connect() as db:
        for table in seed.TABLES:
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == counts[table] == len(expected[table])
        turn = expected["interview_turns"][0]
        stored = db.execute(
            text("SELECT answer_text, evaluation, question, created_at FROM interview_turns WHERE id = :id"),
            {"id": turn["id"]},
        ).one()
        assert tuple(stored) == (
            turn["answer_text"], turn["evaluation"], turn["question"], turn["created_at"],
        )
        job = expected["speech_transcription_jobs"][-1]
        assert db.scalar(
            text("SELECT transcript FROM speech_transcription_jobs WHERE id = :id"), {"id": job["id"]}
        ) == job["transcript"]
