# 15b: index options

2026-12-27. stress size: 1,000 app_users, 50,450 interview_sessions, 302,700 interview_turns, 90,590 interview_follow_ups, 20 speech_transcription_jobs. Local Postgres in Docker on `tmpfs`, not Cloud SQL; synthetic data. Reads are the app's own queries for the champion list and one student's details, median of 7 runs of EXPLAIN ANALYZE. Writes are one bulk statement, rolled back, after a checkpoint and one uncounted run, so that few whole pages are logged. About 1% of answers are waiting for a score, with up to 200 report jobs waiting on them.

## The champion student list

| Index | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| new index | 0.00 MB | 0.00 MB | 11.75 MB | 11.75 MB |

| Read (server time) | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| list, 30 days (default) | 732.19 ms, 404,600 rows, 575,727 buffers | 282.48 ms, 404,600 rows, 574,249 buffers | 105.13 ms, 404,600 rows, 50,059 buffers | 1109.64 ms, 404,600 rows, 575,723 buffers |
| list, all time | 746.41 ms, 404,600 rows, 575,727 buffers | 277.91 ms, 404,600 rows, 574,249 buffers | 103.11 ms, 404,600 rows, 50,059 buffers | 888.63 ms, 404,600 rows, 575,723 buffers |
| list, 7 days | 756.90 ms, 404,600 rows, 575,727 buffers | 281.02 ms, 404,600 rows, 574,249 buffers | 105.77 ms, 404,600 rows, 50,059 buffers | 1119.63 ms, 404,600 rows, 575,723 buffers |
| details, typical student | 0.87 ms, 401 rows, 914 buffers | 0.47 ms, 401 rows, 912 buffers | 0.53 ms, 401 rows, 264 buffers | 1.35 ms, 401 rows, 914 buffers |
| details, heavy student | 6.30 ms, 4,001 rows, 8,447 buffers | 2.31 ms, 4,001 rows, 8,433 buffers | 1.21 ms, 4,001 rows, 2,529 buffers | 10.75 ms, 4,001 rows, 8,447 buffers |

| Write (median) | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| insert answers (5,000 rows) | 40 ms, 10.31 MB WAL, 17,394 records, 270 whole pages | 38 ms, 10.58 MB WAL, 17,353 records, 323 whole pages | 52 ms, 10.84 MB WAL, 22,371 records, 301 whole pages | 44 ms, 11.11 MB WAL, 22,383 records, 328 whole pages |
| edit answers (5,000 rows) | 30 ms, 6.18 MB WAL, 9,347 records, 36 whole pages, 100% HOT | 31 ms, 6.15 MB WAL, 9,594 records, 25 whole pages, 100% HOT | 57 ms, 7.45 MB WAL, 24,812 records, 44 whole pages, 0% HOT | 31 ms, 6.22 MB WAL, 9,537 records, 35 whole pages, 100% HOT |
| save a score (5,000 rows) | 68 ms, 9.77 MB WAL, 20,010 records, 49 whole pages, 78% HOT | 68 ms, 9.69 MB WAL, 19,908 records, 38 whole pages, 79% HOT | 79 ms, 9.87 MB WAL, 21,051 records, 60 whole pages, 77% HOT | 71 ms, 9.84 MB WAL, 21,128 records, 58 whole pages, 78% HOT |

| Index build | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| seconds | 0.00 | 0.00 | 0.40 | 0.06 |

| List, 20 at once | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| p50 / p95 | 1580 / 1814 ms | 697 / 815 ms | 173 / 274 ms | 1690 / 2008 ms |

| After 15,000 new scored answers, no vacuum | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| list, 30 days (default) | 786.58 ms, 604,374 buffers, 0 heap fetches | 310.38 ms, 602,806 buffers, 0 heap fetches | 125.56 ms, 75,638 buffers, 54,914 heap fetches | 807.81 ms, 604,371 buffers, 0 heap fetches |
| list, all time | 782.09 ms, 604,374 buffers, 0 heap fetches | 305.61 ms, 602,806 buffers, 0 heap fetches | 121.38 ms, 75,638 buffers, 54,914 heap fetches | 801.68 ms, 604,371 buffers, 0 heap fetches |
| list, 7 days | 784.69 ms, 604,374 buffers, 0 heap fetches | 340.74 ms, 602,806 buffers, 0 heap fetches | 118.23 ms, 75,638 buffers, 54,914 heap fetches | 796.84 ms, 604,371 buffers, 0 heap fetches |
| details, typical student | 0.89 ms, 977 buffers, 0 heap fetches | 0.48 ms, 975 buffers, 0 heap fetches | 0.35 ms, 300 buffers, 67 heap fetches | 0.97 ms, 975 buffers, 0 heap fetches |
| details, heavy student | 6.71 ms, 8,848 buffers, 0 heap fetches | 2.46 ms, 8,845 buffers, 0 heap fetches | 1.30 ms, 2,811 buffers, 528 heap fetches | 7.74 ms, 8,852 buffers, 0 heap fetches |
