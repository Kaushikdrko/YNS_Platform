# 15a: database paths

- date: 2026-12-27T05:28:56+00:00
- commit: 68845e2 with uncommitted changes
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
| history list, typical | 46.0 | 84.8 | 646.4 | yes | none |
| history list, heavy | 46.1 | 86.8 | 670.3 | yes | none |
| history search, typical | 23.6 | 54.9 | 321.2 | yes | none |
| history search, heavy | 56.9 | 95.7 | 796.4 | yes | none |
| dashboard stats, typical | 41.1 | 87.4 | 594.6 | yes | none |
| dashboard stats, heavy | 495.6 | 772.4 | 6507.8 | **no** | none |
| champion list | 60.7 | 103.9 | 893.3 | yes | none |
| history list, heavy, deep page | 46.9 | 92.4 | 668.4 | yes | none |
| history search, heavy, no match | 36.2 | 55.1 | 486.5 | yes | none |
| speech poll, finished | 5.9 | 17.9 | 76.3 | yes | none |
| speech poll, running | 9.2 | 18.7 | 124.6 | yes | none |

### One request at a time (medians, ms)

| Path | Total | In database | In Python | Server (EXPLAIN) | Queries | Rows returned | Rows read | Response KB p50 | Response KB max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 6.9 | 3.6 | 2.8 | 0.6 | 3.0 | 175 | 171 | 5.5 | 5.6 |
| history list, heavy | 6.7 | 3.5 | 2.6 | 1.7 | 3.0 | 175 | 175 | 5.5 | 5.5 |
| history search, typical | 9.1 | 4.4 | 3.5 | 5.2 | 3.0 | 50 | 153 | 1.6 | 3.3 |
| history search, heavy | 16.7 | 8.9 | 6.9 | 8.9 | 3.0 | 181 | 622 | 5.6 | 5.6 |
| dashboard stats, typical | 6.1 | 3.3 | 2.7 | 1.3 | 3.0 | 175 | 171 | 0.1 | 0.1 |
| dashboard stats, heavy | 32.2 | 15.3 | 16.6 | 3.1 | 5.0 | 1,748 | 9,289 | 0.1 | 0.1 |
| champion list | 29.6 | 27.9 | 1.4 | 32.8 | 1.0 | 25 | 17,540 | 3.7 | 3.7 |
| history list, heavy, deep page | 7.6 | 3.8 | 3.3 | 1.3 | 3.0 | 172 | 172 | 5.6 | 5.6 |
| history search, heavy, no match | 18.0 | 16.7 | 0.9 | 21.3 | 1.0 | 0 | 1,400 | 0.0 | 0.0 |
| speech poll, finished | 2.0 | 1.2 | 0.5 | 0.7 | 2.0 | 1 | 100 | 1.0 | 1.5 |
| speech poll, running | 2.9 | 1.8 | 0.8 | 0.6 | 3.0 | 2 | 101 | 0.1 | 0.1 |

### Connections (ms)

| Path | Checkouts | Held, alone p50 | Held, 20 p95 | Wait p50 | Wait p95 | Connect (mean) | Held during Google call |
| --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 2.0 | 6.0 | 66.1 | 0.0 | 0.0 | 0.5 | 0 |
| history list, heavy | 2.0 | 5.8 | 65.8 | 0.0 | 0.0 | 0.8 | 0 |
| history search, typical | 2.0 | 7.6 | 42.8 | 0.0 | 0.0 | 0.5 | 0 |
| history search, heavy | 2.0 | 15.1 | 80.9 | 0.0 | 0.0 | 0.9 | 0 |
| dashboard stats, typical | 1.0 | 5.5 | 67.4 | 0.0 | 0.0 | 1.0 | 0 |
| dashboard stats, heavy | 1.0 | 30.2 | 633.1 | 0.0 | 0.0 | 3.1 | 0 |
| champion list | 1.0 | 28.9 | 96.3 | 0.0 | 0.0 | 0.7 | 0 |
| history list, heavy, deep page | 2.0 | 6.5 | 70.6 | 0.0 | 0.0 | 0.6 | 0 |
| history search, heavy, no match | 1.0 | 17.3 | 49.2 | 0.0 | 0.0 | 0.6 | 0 |
| speech poll, finished | 1.0 | 1.6 | 7.9 | 0.0 | 0.0 | 0.6 | 0 |
| speech poll, running | 2.0 | 2.3 | 10.9 | 0.0 | 0.0 | 0.5 | 0 |

### Indexes on interview_turns (scans during each path)

| Index | MB | history list, typical | history list, heavy | history search, typical | history search, heavy | dashboard stats, typical | dashboard stats, heavy | champion list | history list, heavy, deep page | history search, heavy, no match | speech poll, finished | speech poll, running |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| interview_turns_pkey | 0.6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| interview_turns_session_id_turn_index_key | 0.7 | 4073 | 4600 | 5810 | 21850 | 4073 | 14950 | 460 | 3680 | 46000 | 0 | 0 |

## stress

1,000 app_users, 50,450 interview_sessions, 302,700 interview_turns, 90,618 interview_follow_ups, 200 speech_transcription_jobs. Database size 1,074 MB. The heavy student has 500 interviews, the others 50. Typical requests cycle through 200 of those others.

### Response time, 20 at once (ms)

| Path | p50 | p95 | p99 | p95 < 300 | Errors |
| --- | --- | --- | --- | --- | --- |
| history list, typical | 51.7 | 94.8 | 756.3 | yes | none |
| history list, heavy | 47.9 | 95.2 | 685.7 | yes | none |
| history search, typical | 43.8 | 75.7 | 611.6 | yes | none |
| history search, heavy | 57.1 | 111.1 | 849.3 | yes | none |
| dashboard stats, typical | 111.0 | 200.4 | 1511.5 | yes | none |
| dashboard stats, heavy | 1848.6 | 4536.3 | 6435.0 | **no** | none |
| champion list | 1803.8 | 2225.3 | 24893.5 | **no** | none |
| history list, heavy, deep page | 45.2 | 93.5 | 666.6 | yes | none |
| history search, heavy, no match | 86.0 | 139.0 | 1220.1 | yes | none |
| speech poll, finished | 6.7 | 16.2 | 75.5 | yes | none |
| speech poll, running | 9.6 | 20.8 | 125.5 | yes | none |

### One request at a time (medians, ms)

| Path | Total | In database | In Python | Server (EXPLAIN) | Queries | Rows returned | Rows read | Response KB p50 | Response KB max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 6.7 | 3.6 | 2.7 | 0.7 | 3.0 | 178 | 180 | 5.6 | 5.7 |
| history list, heavy | 6.5 | 3.6 | 2.6 | 2.0 | 3.0 | 171 | 171 | 5.7 | 5.7 |
| history search, typical | 9.6 | 7.4 | 1.9 | 9.5 | 3.0 | 117 | 409 | 3.6 | 5.6 |
| history search, heavy | 14.2 | 10.7 | 3.1 | 12.0 | 3.0 | 175 | 652 | 5.6 | 5.6 |
| dashboard stats, typical | 11.1 | 6.2 | 4.8 | 2.5 | 3.0 | 440 | 448 | 0.1 | 0.1 |
| dashboard stats, heavy | 82.7 | 36.8 | 41.7 | 6.6 | 8.0 | 4,363 | 4,363 | 0.1 | 0.1 |
| champion list | 1038.0 | 1048.1 | 1.6 | 797.1 | 1.0 | 25 | 404,600 | 3.7 | 3.7 |
| history list, heavy, deep page | 8.0 | 3.3 | 4.7 | 1.2 | 3.0 | 183 | 183 | 5.5 | 5.5 |
| history search, heavy, no match | 43.0 | 41.4 | 1.2 | 71.7 | 1.0 | 0 | 3,500 | 0.0 | 0.0 |
| speech poll, finished | 2.5 | 1.2 | 0.8 | 0.5 | 2.0 | 1 | 1 | 1.1 | 1.5 |
| speech poll, running | 4.7 | 2.3 | 1.7 | 0.7 | 3.0 | 2 | 2 | 0.1 | 0.1 |

### Connections (ms)

| Path | Checkouts | Held, alone p50 | Held, 20 p95 | Wait p50 | Wait p95 | Connect (mean) | Held during Google call |
| --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 2.0 | 5.7 | 70.0 | 0.0 | 0.0 | 0.8 | 0 |
| history list, heavy | 2.0 | 5.8 | 66.1 | 0.0 | 0.0 | 0.8 | 0 |
| history search, typical | 2.0 | 8.8 | 52.2 | 0.0 | 0.0 | 1.0 | 0 |
| history search, heavy | 2.0 | 13.2 | 89.9 | 0.0 | 0.0 | 0.7 | 0 |
| dashboard stats, typical | 1.0 | 10.3 | 150.2 | 0.0 | 0.0 | 0.8 | 0 |
| dashboard stats, heavy | 1.0 | 77.8 | 2097.3 | 0.0 | 2508.0 | 1.7 | 0 |
| champion list | 1.0 | 1037.1 | 2165.9 | 0.0 | 0.0 | 0.8 | 0 |
| history list, heavy, deep page | 2.0 | 7.0 | 63.3 | 0.0 | 0.0 | 0.8 | 0 |
| history search, heavy, no match | 1.0 | 42.0 | 130.9 | 0.0 | 0.0 | 0.6 | 0 |
| speech poll, finished | 1.0 | 1.9 | 9.0 | 0.0 | 0.0 | 0.4 | 0 |
| speech poll, running | 2.0 | 3.5 | 10.4 | 0.0 | 0.0 | 0.5 | 0 |

### Indexes on interview_turns (scans during each path)

| Index | MB | history list, typical | history list, heavy | history search, typical | history search, heavy | dashboard stats, typical | dashboard stats, heavy | champion list | history list, heavy, deep page | history search, heavy, no match | speech poll, finished | speech poll, running |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| interview_turns_pkey | 11.2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| interview_turns_session_id_turn_index_key | 15.4 | 4581 | 4600 | 14563 | 23690 | 11358 | 99360 | 460 | 4600 | 115000 | 0 | 0 |
