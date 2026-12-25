# 15a: database paths

- date: 2026-12-25T19:22:22+00:00
- commit: 14806cf with uncommitted changes
- machine: Apple M6, 12 CPUs, Darwin arm64
- Python: 3.13.18
- Postgres: PostgreSQL 17.12 (Debian 17.12-1.pgdg13+1) on aarch64-unknown-linux-gnu, compiled by gcc (Debian 14.2.0-19) 14.2.0, 64-bit
- Postgres settings: shared_buffers 128MB, work_mem 4MB, max_parallel_workers_per_gather 2, jit on
- requests at once: 20
- requests per path: 200
- one-at-a-time requests: 30
- warmup: 40 untimed requests, 20 at once, before each path
- seed: 15

- Local Postgres in Docker, not Cloud SQL: no network delay, other CPU and memory, other settings.
- The test database is kept in memory (`tmpfs`), so disk reads are unrealistically fast.
- All data is synthetic. The **stress** size is larger than real use is expected to be.
- Freshly loaded, then `VACUUM ANALYZE`: no dead rows or bloat. Caches are warm.
- One Python process calls the service functions directly. No HTTP, sign-in or middleware.
  Response time includes building the response and serializing it to JSON.
- Times at many-at-once are a closed loop: a new request starts when one finishes.
- The requests in flight are threads sharing one Python process, so times at many-at-once
  include waiting for Python's global lock. The one-at-a-time figures show the true cost.
- The pool keeps 5 connections and closes up to 10 overflow ones after use, as the app does.
  Opening them again is a real cost under load, shown in the Connect column.

## realistic

100 app_users, 2,180 interview_sessions, 13,080 interview_turns, 3,914 interview_follow_ups, 99 speech_transcription_jobs. Database size 55 MB. The heavy student has 200 interviews, the others 20. Typical requests cycle through 99 of those others.

### Response time, 20 at once (ms)

| Path | p50 | p95 | p99 | p95 < 300 | Errors |
| --- | --- | --- | --- | --- | --- |
| history list, typical | 41.6 | 73.9 | 593.5 | yes | none |
| history list, heavy | 431.7 | 699.0 | 5823.5 | **no** | none |
| history search, typical | 43.9 | 80.9 | 622.1 | yes | none |
| history search, heavy | 497.7 | 1352.0 | 2050.4 | **no** | none |
| dashboard stats, typical | 37.6 | 71.3 | 543.3 | yes | none |
| dashboard stats, heavy | 413.3 | 704.2 | 5688.2 | **no** | none |
| champion list | 56.6 | 99.3 | 813.1 | yes | none |
| speech poll, finished | 6.0 | 16.6 | 79.0 | yes | none |
| speech poll, running | 9.6 | 21.4 | 127.6 | yes | none |

### One request at a time (medians, ms)

| Path | Total | In database | In Python | Server (EXPLAIN) | Queries | Rows returned | Rows read | Response KB p50 | Response KB max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 7.7 | 3.6 | 3.2 | 0.5 | 3.0 | 175 | 171 | 5.5 | 5.6 |
| history list, heavy | 32.9 | 15.9 | 16.5 | 2.9 | 5.0 | 1,748 | 9,285 | 54.7 | 54.7 |
| history search, typical | 6.8 | 3.4 | 2.9 | 1.1 | 3.0 | 175 | 171 | 1.6 | 3.3 |
| history search, heavy | 33.9 | 15.6 | 17.9 | 3.9 | 5.0 | 1,748 | 9,285 | 13.8 | 13.8 |
| dashboard stats, typical | 6.6 | 3.5 | 2.9 | 1.2 | 3.0 | 175 | 171 | 0.1 | 0.1 |
| dashboard stats, heavy | 30.1 | 14.4 | 15.4 | 2.7 | 5.0 | 1,748 | 9,289 | 0.1 | 0.1 |
| champion list | 26.7 | 25.6 | 1.1 | 28.9 | 1.0 | 25 | 17,540 | 3.7 | 3.7 |
| speech poll, finished | 3.1 | 1.6 | 1.1 | 0.6 | 2.0 | 1 | 100 | 1.0 | 1.5 |
| speech poll, running | 4.5 | 2.2 | 1.8 | 0.9 | 3.0 | 2 | 101 | 0.1 | 0.1 |

### Connections (ms)

| Path | Checkouts | Held, alone p50 | Held, 20 p95 | Wait p50 | Wait p95 | Connect (mean) | Held during Google call |
| --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 2.0 | 6.9 | 54.1 | 0.0 | 0.0 | 0.8 | 0 |
| history list, heavy | 2.0 | 30.4 | 516.3 | 0.0 | 0.0 | 1.0 | 0 |
| history search, typical | 2.0 | 5.6 | 61.2 | 0.0 | 0.0 | 0.8 | 0 |
| history search, heavy | 2.0 | 30.0 | 556.3 | 0.0 | 839.2 | 1.0 | 0 |
| dashboard stats, typical | 1.0 | 6.0 | 58.1 | 0.0 | 0.0 | 1.0 | 0 |
| dashboard stats, heavy | 1.0 | 28.3 | 570.7 | 0.0 | 0.0 | 1.2 | 0 |
| champion list | 1.0 | 26.1 | 88.8 | 0.0 | 0.0 | 0.6 | 0 |
| speech poll, finished | 1.0 | 2.4 | 7.7 | 0.0 | 0.0 | 0.5 | 0 |
| speech poll, running | 2.0 | 3.4 | 10.8 | 0.0 | 0.0 | 0.5 | 0 |

### Indexes on interview_turns (scans during each path)

| Index | MB | history list, typical | history list, heavy | history search, typical | history search, heavy | dashboard stats, typical | dashboard stats, heavy | champion list | speech poll, finished | speech poll, running |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| interview_turns_pkey | 0.6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| interview_turns_session_id_idx | 0.2 | 3310 | 6210 | 3310 | 6210 | 3310 | 6210 | 460 | 0 | 0 |
| interview_turns_session_id_turn_index_key | 0.7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## stress

1,000 app_users, 50,450 interview_sessions, 302,700 interview_turns, 90,618 interview_follow_ups, 200 speech_transcription_jobs. Database size 1,070 MB. The heavy student has 500 interviews, the others 50. Typical requests cycle through 200 of those others.

### Response time, 20 at once (ms)

| Path | p50 | p95 | p99 | p95 < 300 | Errors |
| --- | --- | --- | --- | --- | --- |
| history list, typical | 105.9 | 167.0 | 1386.0 | yes | none |
| history list, heavy | 1937.8 | 3704.0 | 4962.9 | **no** | none |
| history search, typical | 107.2 | 168.2 | 1430.1 | yes | none |
| history search, heavy | 2211.3 | 3790.9 | 4665.2 | **no** | none |
| dashboard stats, typical | 94.7 | 158.8 | 1276.8 | yes | none |
| dashboard stats, heavy | 1730.4 | 3659.3 | 5624.7 | **no** | none |
| champion list | 1525.8 | 1833.0 | 20777.6 | **no** | none |
| speech poll, finished | 5.7 | 17.4 | 78.2 | yes | none |
| speech poll, running | 9.2 | 17.8 | 125.1 | yes | none |

### One request at a time (medians, ms)

| Path | Total | In database | In Python | Server (EXPLAIN) | Queries | Rows returned | Rows read | Response KB p50 | Response KB max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 10.8 | 5.8 | 4.6 | 1.1 | 3.0 | 440 | 448 | 13.7 | 13.8 |
| history list, heavy | 88.9 | 39.4 | 43.2 | 9.4 | 8.0 | 4,363 | 4,363 | 136.7 | 136.7 |
| history search, typical | 11.1 | 5.9 | 5.1 | 2.7 | 3.0 | 440 | 448 | 3.6 | 6.1 |
| history search, heavy | 85.8 | 38.3 | 46.6 | 10.6 | 8.0 | 4,363 | 4,363 | 37.0 | 37.0 |
| dashboard stats, typical | 10.1 | 5.3 | 4.4 | 2.8 | 3.0 | 440 | 448 | 0.1 | 0.1 |
| dashboard stats, heavy | 77.4 | 34.7 | 39.7 | 6.2 | 8.0 | 4,363 | 4,363 | 0.1 | 0.1 |
| champion list | 693.5 | 692.0 | 1.6 | 764.6 | 1.0 | 25 | 404,600 | 3.7 | 3.7 |
| speech poll, finished | 1.6 | 1.0 | 0.3 | 0.6 | 2.0 | 1 | 1 | 1.1 | 1.5 |
| speech poll, running | 2.0 | 1.2 | 0.4 | 0.3 | 3.0 | 2 | 2 | 0.1 | 0.1 |

### Connections (ms)

| Path | Checkouts | Held, alone p50 | Held, 20 p95 | Wait p50 | Wait p95 | Connect (mean) | Held during Google call |
| --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 2.0 | 9.8 | 121.8 | 0.0 | 0.0 | 0.8 | 0 |
| history list, heavy | 2.0 | 82.5 | 1897.5 | 136.8 | 1911.3 | 1.5 | 0 |
| history search, typical | 2.0 | 9.9 | 121.6 | 0.0 | 0.0 | 0.8 | 0 |
| history search, heavy | 2.0 | 75.5 | 2098.1 | 254.3 | 1527.2 | 2.2 | 0 |
| dashboard stats, typical | 1.0 | 9.3 | 129.3 | 0.0 | 0.0 | 1.0 | 0 |
| dashboard stats, heavy | 1.0 | 72.7 | 1946.7 | 0.0 | 2150.1 | 1.9 | 0 |
| champion list | 1.0 | 692.7 | 1748.7 | 0.0 | 0.0 | 0.5 | 0 |
| speech poll, finished | 1.0 | 1.2 | 6.8 | 0.0 | 0.0 | 0.6 | 0 |
| speech poll, running | 2.0 | 1.5 | 10.8 | 0.0 | 0.0 | 0.5 | 0 |

### Indexes on interview_turns (scans during each path)

| Index | MB | history list, typical | history list, heavy | history search, typical | history search, heavy | dashboard stats, typical | dashboard stats, heavy | champion list | speech poll, finished | speech poll, running |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| interview_turns_pkey | 11.2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| interview_turns_session_id_idx | 4.9 | 11071 | 76360 | 11071 | 76360 | 11071 | 76360 | 460 | 0 | 0 |
| interview_turns_session_id_turn_index_key | 15.4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
