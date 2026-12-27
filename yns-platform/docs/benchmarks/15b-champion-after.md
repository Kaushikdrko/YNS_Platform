# 15a: database paths

- date: 2026-12-27T18:22:26+00:00
- commit: c6a6c1a with uncommitted changes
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

100 app_users, 2,180 interview_sessions, 13,080 interview_turns, 3,914 interview_follow_ups, 99 speech_transcription_jobs. Database size 56 MB. The heavy student has 200 interviews, the others 20. Typical requests cycle through 99 of those others.

### Response time, 20 at once (ms)

| Path | p50 | p95 | p99 | p95 < 300 | Errors |
| --- | --- | --- | --- | --- | --- |
| history list, typical | 42.5 | 79.5 | 591.5 | yes | none |
| history list, heavy | 43.8 | 94.6 | 623.5 | yes | none |
| history search, typical | 21.5 | 36.0 | 276.1 | yes | none |
| history search, heavy | 54.0 | 94.4 | 761.6 | yes | none |
| dashboard stats, typical | 38.2 | 76.8 | 545.3 | yes | none |
| dashboard stats, heavy | 445.0 | 1051.8 | 4054.3 | **no** | none |
| champion list | 8.5 | 18.0 | 112.2 | yes | none |
| history list, heavy, deep page | 44.1 | 84.7 | 604.1 | yes | none |
| history search, heavy, no match | 34.5 | 51.4 | 474.0 | yes | none |
| speech poll, finished | 5.8 | 20.2 | 81.9 | yes | none |
| speech poll, running | 10.1 | 17.3 | 118.2 | yes | none |

### One request at a time (medians, ms)

| Path | Total | In database | In Python | Server (EXPLAIN) | Queries | Rows returned | Rows read | Response KB p50 | Response KB max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 7.8 | 3.4 | 4.3 | 0.5 | 3.0 | 175 | 171 | 5.5 | 5.6 |
| history list, heavy | 6.6 | 3.5 | 2.6 | 1.3 | 3.0 | 175 | 175 | 5.5 | 5.5 |
| history search, typical | 9.6 | 4.3 | 4.3 | 4.3 | 3.0 | 50 | 153 | 1.6 | 3.3 |
| history search, heavy | 16.1 | 8.6 | 7.0 | 13.7 | 3.0 | 181 | 622 | 5.6 | 5.6 |
| dashboard stats, typical | 7.7 | 3.3 | 4.3 | 1.7 | 3.0 | 175 | 171 | 0.1 | 0.1 |
| dashboard stats, heavy | 30.4 | 14.8 | 15.5 | 3.5 | 5.0 | 1,748 | 9,289 | 0.1 | 0.1 |
| champion list | 4.7 | 3.3 | 1.2 | 5.6 | 1.0 | 25 | 17,540 | 3.7 | 3.7 |
| history list, heavy, deep page | 7.9 | 3.2 | 4.5 | 1.1 | 3.0 | 172 | 172 | 5.6 | 5.6 |
| history search, heavy, no match | 17.8 | 16.6 | 1.0 | 21.4 | 1.0 | 0 | 1,400 | 0.0 | 0.0 |
| speech poll, finished | 3.1 | 1.6 | 1.1 | 0.5 | 2.0 | 1 | 100 | 1.0 | 1.5 |
| speech poll, running | 3.7 | 2.1 | 1.0 | 0.7 | 3.0 | 2 | 101 | 0.1 | 0.1 |

### Connections (ms)

| Path | Checkouts | Held, alone p50 | Held, 20 p95 | Wait p50 | Wait p95 | Connect (mean) | Held during Google call |
| --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 2.0 | 6.8 | 59.8 | 0.0 | 0.0 | 0.8 | 0 |
| history list, heavy | 2.0 | 5.7 | 64.8 | 0.0 | 0.0 | 0.6 | 0 |
| history search, typical | 2.0 | 8.0 | 24.0 | 0.0 | 0.0 | 0.5 | 0 |
| history search, heavy | 2.0 | 14.7 | 70.0 | 0.0 | 0.0 | 0.6 | 0 |
| dashboard stats, typical | 1.0 | 7.0 | 60.7 | 0.0 | 0.0 | 0.9 | 0 |
| dashboard stats, heavy | 1.0 | 28.6 | 643.5 | 0.0 | 329.0 | 3.8 | 0 |
| champion list | 1.0 | 4.0 | 10.6 | 0.0 | 0.0 | 0.5 | 0 |
| history list, heavy, deep page | 2.0 | 6.8 | 65.0 | 0.0 | 0.0 | 1.1 | 0 |
| history search, heavy, no match | 1.0 | 17.1 | 46.4 | 0.0 | 0.0 | 0.6 | 0 |
| speech poll, finished | 1.0 | 2.4 | 9.0 | 0.0 | 0.0 | 0.6 | 0 |
| speech poll, running | 2.0 | 2.8 | 11.0 | 0.0 | 0.0 | 0.4 | 0 |

### Indexes on interview_turns (scans during each path)

| Index | MB | history list, typical | history list, heavy | history search, typical | history search, heavy | dashboard stats, typical | dashboard stats, heavy | champion list | history list, heavy, deep page | history search, heavy, no match | speech poll, finished | speech poll, running |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| interview_turns_answered_idx | 0.7 | 0 | 0 | 0 | 0 | 0 | 0 | 230 | 0 | 0 | 0 | 0 |
| interview_turns_pkey | 0.6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| interview_turns_session_id_turn_index_key | 0.7 | 4073 | 4600 | 5810 | 21850 | 4073 | 14950 | 460 | 3680 | 46000 | 0 | 0 |

## stress

1,000 app_users, 50,450 interview_sessions, 302,700 interview_turns, 90,618 interview_follow_ups, 200 speech_transcription_jobs. Database size 1,089 MB. The heavy student has 500 interviews, the others 50. Typical requests cycle through 200 of those others.

### Response time, 20 at once (ms)

| Path | p50 | p95 | p99 | p95 < 300 | Errors |
| --- | --- | --- | --- | --- | --- |
| history list, typical | 48.1 | 88.2 | 668.0 | yes | none |
| history list, heavy | 43.8 | 86.5 | 625.6 | yes | none |
| history search, typical | 44.9 | 84.0 | 638.4 | yes | none |
| history search, heavy | 54.0 | 90.9 | 769.2 | yes | none |
| dashboard stats, typical | 95.3 | 166.1 | 1326.7 | yes | none |
| dashboard stats, heavy | 1690.3 | 3929.1 | 6010.6 | **no** | none |
| champion list | 156.6 | 266.2 | 2264.7 | yes | none |
| history list, heavy, deep page | 43.0 | 86.5 | 636.1 | yes | none |
| history search, heavy, no match | 84.8 | 146.0 | 1188.4 | yes | none |
| speech poll, finished | 6.4 | 15.1 | 75.6 | yes | none |
| speech poll, running | 9.4 | 18.9 | 121.4 | yes | none |

### One request at a time (medians, ms)

| Path | Total | In database | In Python | Server (EXPLAIN) | Queries | Rows returned | Rows read | Response KB p50 | Response KB max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 7.8 | 3.5 | 3.7 | 0.7 | 3.0 | 178 | 180 | 5.6 | 5.7 |
| history list, heavy | 7.1 | 3.5 | 3.1 | 1.8 | 3.0 | 171 | 171 | 5.7 | 5.7 |
| history search, typical | 15.3 | 8.1 | 6.4 | 9.3 | 3.0 | 117 | 409 | 3.6 | 5.6 |
| history search, heavy | 18.0 | 9.7 | 7.4 | 12.2 | 3.0 | 175 | 652 | 5.6 | 5.6 |
| dashboard stats, typical | 9.7 | 5.3 | 4.3 | 1.8 | 3.0 | 440 | 448 | 0.1 | 0.1 |
| dashboard stats, heavy | 76.2 | 35.4 | 39.7 | 6.2 | 8.0 | 4,363 | 4,363 | 0.1 | 0.1 |
| champion list | 67.4 | 65.7 | 1.5 | 102.2 | 1.0 | 25 | 404,600 | 3.7 | 3.7 |
| history list, heavy, deep page | 8.3 | 3.4 | 4.4 | 0.8 | 3.0 | 183 | 183 | 5.5 | 5.5 |
| history search, heavy, no match | 42.8 | 41.3 | 1.1 | 44.1 | 1.0 | 0 | 3,500 | 0.0 | 0.0 |
| speech poll, finished | 2.8 | 1.5 | 1.0 | 0.4 | 2.0 | 1 | 1 | 1.1 | 1.5 |
| speech poll, running | 4.3 | 2.0 | 1.6 | 0.2 | 3.0 | 2 | 2 | 0.1 | 0.1 |

### Connections (ms)

| Path | Checkouts | Held, alone p50 | Held, 20 p95 | Wait p50 | Wait p95 | Connect (mean) | Held during Google call |
| --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 2.0 | 7.0 | 63.7 | 0.0 | 0.0 | 1.7 | 0 |
| history list, heavy | 2.0 | 6.2 | 67.1 | 0.0 | 0.0 | 0.7 | 0 |
| history search, typical | 2.0 | 13.4 | 61.4 | 0.0 | 0.0 | 0.7 | 0 |
| history search, heavy | 2.0 | 16.2 | 69.5 | 0.0 | 0.0 | 0.6 | 0 |
| dashboard stats, typical | 1.0 | 9.1 | 134.4 | 0.0 | 0.0 | 0.7 | 0 |
| dashboard stats, heavy | 1.0 | 71.1 | 2005.3 | 0.0 | 2377.3 | 0.9 | 0 |
| champion list | 1.0 | 66.7 | 250.9 | 0.0 | 0.0 | 0.5 | 0 |
| history list, heavy, deep page | 2.0 | 7.2 | 57.4 | 0.0 | 0.0 | 0.9 | 0 |
| history search, heavy, no match | 1.0 | 41.8 | 128.0 | 0.0 | 0.0 | 1.1 | 0 |
| speech poll, finished | 1.0 | 2.3 | 8.7 | 0.0 | 0.0 | 0.5 | 0 |
| speech poll, running | 2.0 | 3.3 | 10.2 | 0.0 | 0.0 | 0.4 | 0 |

### Indexes on interview_turns (scans during each path)

| Index | MB | history list, typical | history list, heavy | history search, typical | history search, heavy | dashboard stats, typical | dashboard stats, heavy | champion list | history list, heavy, deep page | history search, heavy, no match | speech poll, finished | speech poll, running |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| interview_turns_answered_idx | 15.4 | 0 | 0 | 0 | 0 | 0 | 0 | 230 | 0 | 0 | 0 | 0 |
| interview_turns_pkey | 11.2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| interview_turns_session_id_turn_index_key | 15.4 | 4581 | 4600 | 14563 | 23690 | 11358 | 99360 | 460 | 4600 | 115000 | 0 | 0 |
