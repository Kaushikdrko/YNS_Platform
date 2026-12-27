# 15b: index options

2026-12-27. stress size: 1,000 app_users, 50,450 interview_sessions, 302,700 interview_turns, 90,590 interview_follow_ups, 20 speech_transcription_jobs. Local Postgres in Docker on `tmpfs`, not Cloud SQL; synthetic data. Reads are the app's own queries for the student with 500 interviews, median of 7 runs of EXPLAIN ANALYZE. Writes are one bulk statement, rolled back, after a checkpoint and one uncounted run, so that few whole pages are logged. About 1% of answers are waiting for a score, with up to 200 report jobs waiting on them.

## Indexes for the history list

| Index | no list index | partial (user_id, created_at DESC, id DESC) completed | full (user_id, status, created_at, id) |
| --- | --- | --- | --- |
| new index | 0.00 MB | 2.86 MB | 3.74 MB |

| Read (server time) | no list index | partial (user_id, created_at DESC, id DESC) completed | full (user_id, status, created_at, id) |
| --- | --- | --- | --- |
| list, first page | 0.30 ms, 655 rows, 939 buffers | 0.16 ms, 176 rows, 468 buffers | 0.16 ms, 176 rows, 467 buffers |
| list, deep page | 0.29 ms, 653 rows, 930 buffers | 0.16 ms, 174 rows, 458 buffers | 0.15 ms, 174 rows, 458 buffers |
| list, type filter | 1.02 ms, 661 rows, 947 buffers | 0.96 ms, 661 rows, 947 buffers | 0.96 ms, 661 rows, 947 buffers |
| search, common word | 39.36 ms, 3,162 rows, 31,063 buffers | 6.96 ms, 666 rows, 5,711 buffers | 7.56 ms, 666 rows, 5,712 buffers |
| search, no match | 41.95 ms, 3,500 rows, 35,566 buffers | 44.79 ms, 3,500 rows, 35,571 buffers | 46.59 ms, 3,500 rows, 35,578 buffers |
| one session's answers | 0.02 ms, 9 rows, 24 buffers | 0.03 ms, 9 rows, 24 buffers | 0.02 ms, 9 rows, 24 buffers |
| one answer | 0.02 ms, 1 rows, 7 buffers | 0.02 ms, 1 rows, 7 buffers | 0.02 ms, 1 rows, 7 buffers |
| dashboard stats | 2.95 ms, 4,381 rows, 8,935 buffers | 3.31 ms, 4,381 rows, 8,962 buffers | 2.98 ms, 4,381 rows, 8,944 buffers |
| all completed sessions | 0.18 ms, 500 rows, 496 buffers | 0.18 ms, 500 rows, 496 buffers | 0.18 ms, 500 rows, 496 buffers |
| unfinished session | 0.09 ms, 500 rows, 496 buffers | 0.09 ms, 500 rows, 496 buffers | 0.01 ms, 0 rows, 3 buffers |
| daily limit | 0.10 ms, 500 rows, 496 buffers | 0.10 ms, 500 rows, 496 buffers | 0.02 ms, 2 rows, 9 buffers |
| champion list | 750.82 ms, 404,600 rows, 575,727 buffers | 1086.85 ms, 404,600 rows, 575,727 buffers | 1076.68 ms, 404,600 rows, 564,914 buffers |
| weekly progress | 0.70 ms, 3,500 rows, 2,449 buffers | 0.74 ms, 3,500 rows, 2,449 buffers | 0.65 ms, 3,500 rows, 1,962 buffers |
| sweep, reports awaiting answers | 0.84 ms, 1,000 rows, 2,191 buffers | 0.66 ms, 800 rows, 1,704 buffers | 0.64 ms, 800 rows, 1,567 buffers |

| Write (median) | no list index | partial (user_id, created_at DESC, id DESC) completed | full (user_id, status, created_at, id) |
| --- | --- | --- | --- |
| insert sessions (5,000 rows) | 24 ms, 9.41 MB WAL, 20,287 records, 48 whole pages | 24 ms, 9.38 MB WAL, 20,291 records, 48 whole pages | 30 ms, 10.06 MB WAL, 25,352 records, 46 whole pages |
| complete sessions (5,000 rows) | 32 ms, 9.56 MB WAL, 24,851 records, 30 whole pages | 37 ms, 10.10 MB WAL, 30,031 records, 27 whole pages | 28 ms, 9.99 MB WAL, 29,993 records, 13 whole pages |
| insert answers (5,000 rows) | 41 ms, 10.87 MB WAL, 22,394 records, 308 whole pages | 42 ms, 10.85 MB WAL, 22,420 records, 315 whole pages | 41 ms, 10.73 MB WAL, 22,409 records, 291 whole pages |
| edit answers (5,000 rows) | 51 ms, 12.12 MB WAL, 27,956 records, 437 whole pages | 52 ms, 13.14 MB WAL, 27,982 records, 601 whole pages | 52 ms, 12.23 MB WAL, 27,937 records, 459 whole pages |

## `interview_turns_session_id_idx`

| Index | with session_id index | without it |
| --- | --- | --- |
| the index | 3.70 MB | 0.00 MB |

| Read (server time) | with session_id index | without it |
| --- | --- | --- |
| list, first page | 0.16 ms, 176 rows, 468 buffers | 0.17 ms, 176 rows, 470 buffers |
| list, deep page | 0.16 ms, 174 rows, 458 buffers | 0.16 ms, 174 rows, 463 buffers |
| list, type filter | 0.96 ms, 661 rows, 947 buffers | 0.95 ms, 661 rows, 952 buffers |
| search, common word | 7.39 ms, 666 rows, 5,706 buffers | 7.22 ms, 666 rows, 5,675 buffers |
| search, no match | 47.74 ms, 3,500 rows, 35,571 buffers | 46.87 ms, 3,500 rows, 35,604 buffers |
| one session's answers | 0.02 ms, 9 rows, 24 buffers | 0.02 ms, 9 rows, 24 buffers |
| one answer | 0.02 ms, 1 rows, 7 buffers | 0.02 ms, 1 rows, 7 buffers |
| dashboard stats | 3.38 ms, 4,381 rows, 8,932 buffers | 3.37 ms, 4,381 rows, 9,308 buffers |
| all completed sessions | 0.18 ms, 500 rows, 496 buffers | 0.18 ms, 500 rows, 496 buffers |
| unfinished session | 0.10 ms, 500 rows, 496 buffers | 0.09 ms, 500 rows, 496 buffers |
| daily limit | 0.10 ms, 500 rows, 496 buffers | 0.09 ms, 500 rows, 496 buffers |
| champion list | 1104.36 ms, 404,600 rows, 575,727 buffers | 1055.24 ms, 404,600 rows, 575,726 buffers |
| weekly progress | 0.69 ms, 3,500 rows, 2,449 buffers | 0.77 ms, 3,500 rows, 2,810 buffers |
| sweep, reports awaiting answers | 0.58 ms, 800 rows, 1,509 buffers | 0.72 ms, 800 rows, 1,862 buffers |

| Write (median) | with session_id index | without it |
| --- | --- | --- |
| insert sessions (5,000 rows) | 24 ms, 9.45 MB WAL, 20,287 records, 53 whole pages | 25 ms, 9.37 MB WAL, 20,281 records, 38 whole pages |
| complete sessions (5,000 rows) | 37 ms, 10.09 MB WAL, 30,005 records, 26 whole pages | 38 ms, 10.16 MB WAL, 30,019 records, 37 whole pages |
| insert answers (5,000 rows) | 41 ms, 11.26 MB WAL, 22,489 records, 365 whole pages | 38 ms, 10.60 MB WAL, 17,356 records, 327 whole pages |
| edit answers (5,000 rows) | 51 ms, 12.55 MB WAL, 27,924 records, 507 whole pages | 44 ms, 11.87 MB WAL, 23,120 records, 455 whole pages |
