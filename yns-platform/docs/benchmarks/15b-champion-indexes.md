# 15b: index options

2026-12-27. stress size: 1,000 app_users, 50,450 interview_sessions, 302,700 interview_turns, 90,590 interview_follow_ups, 20 speech_transcription_jobs. Local Postgres in Docker on `tmpfs`, not Cloud SQL; synthetic data. Reads are the app's own queries for the champion list and one student's details, median of 7 runs of EXPLAIN ANALYZE. Writes are one bulk statement, rolled back, after a checkpoint and one uncounted run, so that few whole pages are logged. About 1% of answers are waiting for a score, with up to 200 report jobs waiting on them.

## The champion student list

| Index | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| new index | 0.00 MB | 0.00 MB | 11.75 MB | 11.75 MB |

| Read (server time) | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| list, 30 days (default) | 748.27 ms, 404,600 rows, 575,727 buffers | 276.77 ms, 404,600 rows, 574,249 buffers | 97.89 ms, 404,600 rows, 50,223 buffers | 1108.46 ms, 404,600 rows, 575,724 buffers |
| list, all time | 716.65 ms, 404,600 rows, 575,727 buffers | 273.14 ms, 404,600 rows, 574,249 buffers | 96.51 ms, 404,600 rows, 50,223 buffers | 1078.01 ms, 404,600 rows, 575,724 buffers |
| list, 7 days | 744.30 ms, 404,600 rows, 575,727 buffers | 283.63 ms, 404,600 rows, 574,249 buffers | 97.13 ms, 404,600 rows, 50,223 buffers | 1094.27 ms, 404,600 rows, 575,724 buffers |
| details, typical student | 0.87 ms, 401 rows, 914 buffers | 0.46 ms, 401 rows, 912 buffers | 0.30 ms, 401 rows, 262 buffers | 1.31 ms, 401 rows, 914 buffers |
| details, heavy student | 7.02 ms, 4,001 rows, 8,447 buffers | 2.33 ms, 4,001 rows, 8,433 buffers | 1.15 ms, 4,001 rows, 2,529 buffers | 8.26 ms, 4,001 rows, 8,447 buffers |

| Write (median) | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| insert answers (5,000 rows) | 38 ms, 10.51 MB WAL, 17,493 records, 301 whole pages | 38 ms, 10.14 MB WAL, 17,393 records, 258 whole pages | 52 ms, 11.29 MB WAL, 22,458 records, 358 whole pages | 43 ms, 11.60 MB WAL, 22,353 records, 406 whole pages |
| edit answers (5,000 rows) | 30 ms, 6.06 MB WAL, 9,296 records, 35 whole pages, 100% HOT | 30 ms, 6.13 MB WAL, 9,467 records, 42 whole pages, 100% HOT | 52 ms, 7.34 MB WAL, 24,816 records, 35 whole pages, 0% HOT | 31 ms, 6.26 MB WAL, 9,487 records, 38 whole pages, 100% HOT |
| save a score (5,000 rows) | 69 ms, 10.71 MB WAL, 20,007 records, 181 whole pages, 78% HOT | 67 ms, 9.65 MB WAL, 19,894 records, 34 whole pages, 79% HOT | 72 ms, 10.44 MB WAL, 21,083 records, 218 whole pages, 78% HOT | 70 ms, 9.83 MB WAL, 21,097 records, 45 whole pages, 77% HOT |

| Index build | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| seconds | 0.00 | 0.00 | 0.37 | 0.06 |

| List, 20 at once | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| p50 / p95 | 1538 / 1780 ms | 674 / 714 ms | 157 / 251 ms | 1598 / 2071 ms |

| After 15,000 new scored answers, no vacuum | nothing | query: first character | partial index | full index |
| --- | --- | --- | --- | --- |
| list, 30 days (default) | 767.10 ms, 604,359 buffers, 0 heap fetches | 305.80 ms, 602,804 buffers, 0 heap fetches | 111.98 ms, 76,745 buffers, 55,466 heap fetches | 812.40 ms, 604,369 buffers, 0 heap fetches |
| list, all time | 789.13 ms, 604,359 buffers, 0 heap fetches | 299.66 ms, 602,804 buffers, 0 heap fetches | 111.21 ms, 76,745 buffers, 55,466 heap fetches | 786.78 ms, 604,369 buffers, 0 heap fetches |
| list, 7 days | 779.14 ms, 604,359 buffers, 0 heap fetches | 304.57 ms, 602,804 buffers, 0 heap fetches | 111.86 ms, 76,745 buffers, 55,466 heap fetches | 793.76 ms, 604,369 buffers, 0 heap fetches |
| details, typical student | 0.99 ms, 977 buffers, 0 heap fetches | 0.47 ms, 975 buffers, 0 heap fetches | 0.32 ms, 302 buffers, 70 heap fetches | 0.99 ms, 975 buffers, 0 heap fetches |
| details, heavy student | 7.60 ms, 8,859 buffers, 0 heap fetches | 2.42 ms, 8,845 buffers, 0 heap fetches | 1.24 ms, 2,849 buffers, 575 heap fetches | 7.57 ms, 8,852 buffers, 0 heap fetches |
