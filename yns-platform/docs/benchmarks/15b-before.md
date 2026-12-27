# 15a: database paths

- date: 2026-12-27T02:56:29+00:00
- commit: de4c6c8 with uncommitted changes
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
| history list, typical | 42.6 | 83.1 | 601.7 | yes | none |
| history list, heavy | 528.9 | 1373.8 | 4116.4 | **no** | none |
| history search, typical | 55.5 | 108.1 | 789.8 | yes | none |
| history search, heavy | 665.4 | 1455.3 | 2315.3 | **no** | none |
| dashboard stats, typical | 46.4 | 96.8 | 616.2 | yes | none |
| dashboard stats, heavy | 528.0 | 913.0 | 5985.5 | **no** | none |
| champion list | 63.9 | 125.0 | 924.5 | yes | none |
| speech poll, finished | 6.8 | 14.7 | 77.2 | yes | none |
| speech poll, running | 10.9 | 21.9 | 140.7 | yes | none |

### One request at a time (medians, ms)

| Path | Total | In database | In Python | Server (EXPLAIN) | Queries | Rows returned | Rows read | Response KB p50 | Response KB max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 6.2 | 3.3 | 2.4 | 1.3 | 3.0 | 175 | 171 | 5.5 | 5.6 |
| history list, heavy | 34.9 | 16.6 | 17.2 | 3.8 | 5.0 | 1,748 | 9,285 | 54.7 | 54.7 |
| history search, typical | 6.0 | 3.2 | 2.4 | 0.9 | 3.0 | 175 | 171 | 1.6 | 3.3 |
| history search, heavy | 39.2 | 17.9 | 20.3 | 3.0 | 5.0 | 1,748 | 9,285 | 13.8 | 13.8 |
| dashboard stats, typical | 5.0 | 2.8 | 2.0 | 1.1 | 3.0 | 175 | 171 | 0.1 | 0.1 |
| dashboard stats, heavy | 35.3 | 16.9 | 18.0 | 2.3 | 5.0 | 1,748 | 9,289 | 0.1 | 0.1 |
| champion list | 31.7 | 31.0 | 0.4 | 32.6 | 1.0 | 25 | 17,540 | 3.7 | 3.7 |
| speech poll, finished | 1.3 | 0.8 | 0.2 | 0.2 | 2.0 | 1 | 100 | 1.0 | 1.5 |
| speech poll, running | 2.4 | 1.5 | 0.5 | 0.5 | 3.0 | 2 | 101 | 0.1 | 0.1 |

### Connections (ms)

| Path | Checkouts | Held, alone p50 | Held, 20 p95 | Wait p50 | Wait p95 | Connect (mean) | Held during Google call |
| --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 2.0 | 5.3 | 52.3 | 0.0 | 0.0 | 0.6 | 0 |
| history list, heavy | 2.0 | 32.2 | 609.9 | 0.0 | 932.8 | 0.9 | 0 |
| history search, typical | 2.0 | 5.0 | 67.4 | 0.0 | 0.0 | 0.6 | 0 |
| history search, heavy | 2.0 | 34.3 | 695.8 | 0.0 | 820.6 | 0.9 | 0 |
| dashboard stats, typical | 1.0 | 4.6 | 80.6 | 0.0 | 0.0 | 0.7 | 0 |
| dashboard stats, heavy | 1.0 | 33.1 | 689.6 | 0.0 | 0.0 | 1.2 | 0 |
| champion list | 1.0 | 31.3 | 104.7 | 0.0 | 0.0 | 0.7 | 0 |
| speech poll, finished | 1.0 | 1.0 | 8.3 | 0.0 | 0.0 | 0.6 | 0 |
| speech poll, running | 2.0 | 1.8 | 12.8 | 0.0 | 0.0 | 0.5 | 0 |

### Indexes on interview_turns (scans during each path)

| Index | MB | history list, typical | history list, heavy | history search, typical | history search, heavy | dashboard stats, typical | dashboard stats, heavy | champion list | speech poll, finished | speech poll, running |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| interview_turns_pkey | 0.6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| interview_turns_session_id_idx | 0.2 | 3310 | 6210 | 3310 | 6210 | 3310 | 6210 | 460 | 0 | 0 |
| interview_turns_session_id_turn_index_key | 0.7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## stress

1,000 app_users, 50,450 interview_sessions, 302,700 interview_turns, 90,618 interview_follow_ups, 200 speech_transcription_jobs. Database size 1,075 MB. The heavy student has 500 interviews, the others 50. Typical requests cycle through 200 of those others.

### Response time, 20 at once (ms)

| Path | p50 | p95 | p99 | p95 < 300 | Errors |
| --- | --- | --- | --- | --- | --- |
| history list, typical | 136.8 | 229.3 | 1832.3 | yes | none |
| history list, heavy | 2267.5 | 4287.8 | 5404.3 | **no** | none |
| history search, typical | 132.1 | 215.9 | 1802.0 | yes | none |
| history search, heavy | 2882.2 | 4410.0 | 5517.3 | **no** | none |
| dashboard stats, typical | 129.6 | 313.0 | 1719.0 | **no** | none |
| dashboard stats, heavy | 1932.8 | 3979.6 | 5304.3 | **no** | none |
| champion list | 1678.2 | 1893.7 | 22838.4 | **no** | none |
| speech poll, finished | 6.5 | 19.4 | 75.8 | yes | none |
| speech poll, running | 10.0 | 21.6 | 132.9 | yes | none |

### One request at a time (medians, ms)

| Path | Total | In database | In Python | Server (EXPLAIN) | Queries | Rows returned | Rows read | Response KB p50 | Response KB max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 11.5 | 5.9 | 5.1 | 1.5 | 3.0 | 440 | 448 | 13.7 | 13.8 |
| history list, heavy | 104.2 | 45.4 | 53.5 | 10.5 | 8.0 | 4,363 | 4,363 | 136.7 | 136.7 |
| history search, typical | 13.0 | 6.3 | 6.1 | 1.3 | 3.0 | 440 | 448 | 3.6 | 6.1 |
| history search, heavy | 127.3 | 45.2 | 73.1 | 9.5 | 8.0 | 4,363 | 4,363 | 37.0 | 37.0 |
| dashboard stats, typical | 11.7 | 6.3 | 5.2 | 1.2 | 3.0 | 440 | 448 | 0.1 | 0.1 |
| dashboard stats, heavy | 84.5 | 37.5 | 45.2 | 6.4 | 8.0 | 4,363 | 4,363 | 0.1 | 0.1 |
| champion list | 737.4 | 735.7 | 1.7 | 755.3 | 1.0 | 25 | 404,600 | 3.7 | 3.7 |
| speech poll, finished | 2.3 | 1.3 | 0.6 | 0.4 | 2.0 | 1 | 1 | 1.1 | 1.5 |
| speech poll, running | 4.7 | 2.3 | 1.6 | 0.5 | 3.0 | 2 | 2 | 0.1 | 0.1 |

### Connections (ms)

| Path | Checkouts | Held, alone p50 | Held, 20 p95 | Wait p50 | Wait p95 | Connect (mean) | Held during Google call |
| --- | --- | --- | --- | --- | --- | --- | --- |
| history list, typical | 2.0 | 10.4 | 173.6 | 0.0 | 0.0 | 0.8 | 0 |
| history list, heavy | 2.0 | 95.6 | 2395.0 | 146.7 | 2110.7 | 1.5 | 0 |
| history search, typical | 2.0 | 11.2 | 172.8 | 0.0 | 0.0 | 1.1 | 0 |
| history search, heavy | 2.0 | 110.7 | 2868.2 | 276.9 | 1745.6 | 1.9 | 0 |
| dashboard stats, typical | 1.0 | 10.5 | 223.5 | 0.0 | 10.3 | 0.9 | 0 |
| dashboard stats, heavy | 1.0 | 78.5 | 2156.2 | 0.0 | 1994.1 | 1.8 | 0 |
| champion list | 1.0 | 736.4 | 1856.2 | 0.0 | 0.0 | 0.7 | 0 |
| speech poll, finished | 1.0 | 1.8 | 9.3 | 0.0 | 0.0 | 0.6 | 0 |
| speech poll, running | 2.0 | 3.5 | 10.9 | 0.0 | 0.0 | 0.4 | 0 |

### Indexes on interview_turns (scans during each path)

| Index | MB | history list, typical | history list, heavy | history search, typical | history search, heavy | dashboard stats, typical | dashboard stats, heavy | champion list | speech poll, finished | speech poll, running |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| interview_turns_pkey | 11.2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| interview_turns_session_id_idx | 4.9 | 11071 | 76360 | 11071 | 76360 | 11071 | 76360 | 460 | 0 | 0 |
| interview_turns_session_id_turn_index_key | 15.4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
