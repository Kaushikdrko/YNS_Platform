"""Synthetic students, interviews and answers for ``measure_db_paths``.

Sessions are made in time order with the students mixed together, so one student's
rows are spread through the tables as they would be after a year of use. Text is
random words of varying length, because repeated text compresses unrealistically.
Rows are loaded with COPY. Nothing here imports ``app``.
"""

import io
import itertools
import json
import random
import uuid
from datetime import datetime, timedelta
from typing import Any, Iterator, NamedTuple


class Size(NamedTuple):
    name: str
    students: int
    interviews: int  # for each student
    heavy_interviews: int  # for the one student with a long history
    synthetic_note: str = ""


QUESTIONS_PER_INTERVIEW = 6
FOLLOW_UP_SHARE = 0.3
# Appears in this share of answers, so a history search finds some interviews and not all.
SEARCH_WORD = "robotics"
SEARCH_WORD_SHARE = 0.05
_SESSIONS_PER_BATCH = 500
_SKILLS = ("specificity", "self_awareness", "ownership", "alignment_to_passion",
           "communication_clarity", "problem_solving", "technical_depth")
_USER_TYPES = ("high_school", "college_student", "recent_graduate")

COLUMNS = {
    "app_users": ("id", "email", "name", "user_type", "onboarding_completed",
                  "created_at", "updated_at"),
    "interview_sessions": ("id", "user_id", "session_type", "status", "session_plan",
                           "started_at", "completed_at", "created_at"),
    "interview_turns": ("id", "session_id", "turn_index", "question", "answer_text",
                        "evaluation", "created_at", "answer_version", "evaluation_status",
                        "evaluation_source"),
    "interview_follow_ups": ("id", "turn_id", "sequence", "kind", "question", "reply_text",
                             "created_at", "replied_at"),
    "speech_transcription_jobs": ("id", "user_id", "session_id", "storage_path",
                                  "operation_name", "status", "transcript", "audio_size_bytes",
                                  "audio_duration_ms", "created_at", "updated_at",
                                  "completed_at", "expires_at"),
}
# Parents first, for the foreign keys.
TABLES = tuple(COLUMNS)


class Job(NamedTuple):
    user_id: str
    session_id: str
    job_id: str


class People(NamedTuple):
    """The ids the measured requests are made with."""

    heavy: str
    typical: list[str]
    completed_jobs: list[Job]
    processing_jobs: list[Job]
    heavy_interviews: int


class Text:
    """Random words, common ones more often, as in real writing."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        letters = "etaoinshrdlucmfwypvbgk"
        self.words = [
            "".join(rng.choices(letters, k=rng.randint(2, 9))) for _ in range(5000)
        ]
        self.weights = list(itertools.accumulate(1 / (rank + 3) for rank in range(len(self.words))))

    def words_of(self, low: int, high: int) -> str:
        return " ".join(self.rng.choices(
            self.words, cum_weights=self.weights, k=self.rng.randint(low, high)
        ))

    def answer(self) -> str:
        """About a spoken answer: mostly 500 to 1,500 characters, some much longer."""
        count = min(450, max(30, int(self.rng.lognormvariate(5.0, 0.5))))
        answer = self.words_of(count, count)
        if self.rng.random() < SEARCH_WORD_SHARE:
            answer = f"{SEARCH_WORD} {answer}"
        return answer


class Dataset:
    """One size's rows, in batches that can each be loaded in table order."""

    def __init__(self, size: Size, seed: int, now: datetime, typical: int = 20) -> None:
        self.size = size
        self.now = now
        self.rng = random.Random(seed)
        self.text = Text(self.rng)
        self.users = [self._id() for _ in range(size.students)]
        # The first student is the heavy one.
        self.owners = [0] * size.heavy_interviews + [
            student for student in range(1, size.students) for _ in range(size.interviews)
        ]
        self.rng.shuffle(self.owners)
        sample = self.rng.sample(self.users[1:], min(typical, size.students - 1))
        self.people = People(self.users[0], sample, [], [], size.heavy_interviews)
        # Which of a typical student's sessions get a transcription job.
        self._wants_job = {user: status for user, status in zip(
            sample, itertools.cycle(("completed", "processing"))
        )}

    @property
    def sessions(self) -> int:
        return len(self.owners)

    def _id(self) -> str:
        return str(uuid.UUID(int=self.rng.getrandbits(128), version=4))

    def batches(self) -> Iterator[dict[str, list[tuple]]]:
        start = self.now - timedelta(days=365)
        step = (timedelta(days=365) - timedelta(hours=1)) / self.sessions
        rows = self._empty()
        for number, user in enumerate(self.users):
            rows["app_users"].append((
                user, f"student{number}@example.org", f"Student {self.text.words_of(1, 2)}",
                _USER_TYPES[number % len(_USER_TYPES)], True, start, start,
            ))
        for number, owner in enumerate(self.owners):
            self._add_session(rows, self.users[owner], start + step * number)
            if (number + 1) % _SESSIONS_PER_BATCH == 0:
                yield rows
                rows = self._empty()
        if any(rows.values()):
            yield rows

    @staticmethod
    def _empty() -> dict[str, list[tuple]]:
        return {table: [] for table in TABLES}

    def _add_session(self, rows: dict, user: str, started: datetime) -> None:
        session = self._id()
        session_type = self.rng.choice(("behavioral", "technical", "mixed"))
        questions = [self._question(index) for index in range(QUESTIONS_PER_INTERVIEW)]
        plan = {
            "session_type": session_type, "questions": questions, "target_minutes": 20,
            "job_posting_context": None, "use_job_posting": True,
        }
        completed = started + timedelta(seconds=self.rng.randint(300, 1800))
        rows["interview_sessions"].append(
            (session, user, session_type, "completed", plan, started, completed, started)
        )
        for index, question in enumerate(questions):
            answered = started + (completed - started) * (index + 1) / QUESTIONS_PER_INTERVIEW
            self._add_turn(rows, session, index, question, answered)
        if status := self._wants_job.pop(user, None):
            self._add_job(rows, user, session, status)

    def _question(self, index: int) -> dict[str, Any]:
        return {
            "id": f"q{index + 1}", "category": "behavioral", "difficulty": "core",
            "text": self.text.words_of(12, 30) + "?", "intent": self.text.words_of(4, 12),
            "rubric_focus": self.rng.sample(_SKILLS, 2),
        }

    def _add_turn(self, rows: dict, session: str, index: int, question: dict,
                  created: datetime) -> None:
        turn = self._id()
        answer = self.text.answer()
        words = answer.split()
        evaluation = {
            "dimensions": [
                {
                    "name": skill, "score": self.rng.randint(1, 5),
                    "rationale": self.text.words_of(20, 50),
                    "quote": " ".join(words[: self.rng.randint(6, 20)]),
                }
                for skill in question["rubric_focus"]
            ],
            "overall": self.rng.randint(1, 5),
            "notable_strengths": [self.text.words_of(8, 20)],
            "notable_gaps": [self.text.words_of(8, 20)],
        }
        source = {"prompt_version": "synthetic", "model": "synthetic", "answer_version": 1}
        rows["interview_turns"].append(
            (turn, session, index, question, answer, evaluation, created, 1, "scored", source)
        )
        if self.rng.random() < FOLLOW_UP_SHARE:
            rows["interview_follow_ups"].append((
                self._id(), turn, 1, "probe", self.text.words_of(10, 25) + "?",
                self.text.words_of(20, 120), created, created,
            ))

    def _add_job(self, rows: dict, user: str, session: str, status: str) -> None:
        job = self._id()
        done = status == "completed"
        rows["speech_transcription_jobs"].append((
            job, user, session, f"transcriptions/{user}/{session}/{job}.wav",
            f"synthetic-operations/{job}", status, self.text.words_of(80, 200) if done else None,
            2_000_000, 60_000, self.now, self.now, self.now if done else None,
            self.now + timedelta(hours=24),
        ))
        jobs = self.people.completed_jobs if done else self.people.processing_jobs
        jobs.append(Job(user, session, job))


def copy_value(value: Any) -> str:
    """One field in COPY's text format."""
    if value is None:
        return r"\N"
    if isinstance(value, bool):
        return "t" if value else "f"
    if isinstance(value, datetime):
        return value.isoformat()
    text = json.dumps(value) if isinstance(value, (dict, list)) else str(value)
    return (
        text.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")
    )


def copy_lines(rows: list[tuple]) -> str:
    return "".join("\t".join(map(copy_value, row)) + "\n" for row in rows)


def load(connection: Any, dataset: Dataset) -> dict[str, int]:
    """COPY the dataset through a psycopg2 connection and commit. Returns rows per table."""
    counts = dict.fromkeys(TABLES, 0)
    report_every = max(1, dataset.sessions // 10)
    reported = 0
    with connection.cursor() as cursor:
        for batch in dataset.batches():
            for table in TABLES:
                if rows := batch[table]:
                    cursor.copy_expert(
                        f"COPY {table} ({', '.join(COLUMNS[table])}) FROM STDIN",
                        io.StringIO(copy_lines(rows)),
                    )
                    counts[table] += len(rows)
            if counts["interview_sessions"] - reported >= report_every:
                reported = counts["interview_sessions"]
                print(f"  seeded {reported:,} of {dataset.sessions:,} interviews", flush=True)
    connection.commit()
    return counts
