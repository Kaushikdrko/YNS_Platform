# API load test: after-queue

- date: 2026-12-25T20:40:11+00:00
- commit: 065affd
- uncommitted changes: yes
- machine: Apple M6, 12 CPUs, Darwin arm64
- Python: 3.13.18
- provider: normal
- provider seconds: scoring 1.3-4.1, planning 3.9-4.6, report 2.2-2.6 (slow: x2.5; rate-limited: 30% get a 429)
- scoring mode: queue
- client: one for each student, connected before each run
- tracing: off
- uvicorn workers: 1 in the API, 1 in the worker
- thread limit: 40
- DB pool: 5 + 10 overflow, 30 s wait
- open file limit: 1048575
- seed: 1
- levels: [0, 10, 20, 30, 40, 60, 80]
- runs per level: 3
- warm-up / window / class spread, s: 3 / 12 / 2
- saves / histories per second: 5 / 2
- queue: stand-in; QueueSettings(max_concurrent=10, per_second=5, max_attempts=6, min_backoff=10, max_backoff=300, max_doublings=4, request_timeout=90, sweep_seconds=120, worker_concurrency=10)
- shares delivered twice / dropped: 0 / 0

Answer saving did not stall at any level tried (a stall is a median run p95 of successful saves over 300 ms).

Over twice idle (not a stall by itself): no level judged. Idle save p95, median of runs (min-max): 21 (21-21) ms.

Only the levels tested were measured, so the real threshold could lie between two of them.

## Latency

Milliseconds from the scheduled send time, pooled over valid runs, failed requests included. With few samples p99 is close to the maximum.

| level | endpoint | samples | p50 | p95 | p99 | run p95 median (min-max) | errors |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | save | 180 | 18 | 21 | 22 | 21 (21-21) | none |
| 0 | history | 72 | 17 | 20 | 22 | 20 (19-21) | none |
| 10 | save | 180 | 17 | 21 | 22 | 20 (19-21) | none |
| 10 | history | 72 | 16 | 20 | 24 | 20 (19-20) | none |
| 10 | finish | 30 | 19 | 24 | 25 | 24 (22-25) | none |
| 10 | report check | 30 | 7 | 10 | 14 | 10 (8-14) | none |
| 10 | status | 120 | 12 | 18 | 23 | 17 (17-18) | none |
| 10 | session | 120 | 13 | 18 | 28 | 18 (17-22) | none |
| 10 | report read | 30 | 7 | 10 | 10 | 10 (9-10) | none |
| 20 | save | 180 | 17 | 21 | 24 | 21 (20-21) | none |
| 20 | history | 72 | 15 | 20 | 23 | 19 (19-22) | none |
| 20 | finish | 60 | 17 | 25 | 26 | 24 (22-26) | none |
| 20 | report check | 60 | 6 | 8 | 8 | 8 (7-8) | none |
| 20 | status | 296 | 13 | 21 | 25 | 21 (20-22) | none |
| 20 | session | 296 | 14 | 22 | 25 | 22 (19-23) | none |
| 20 | report read | 60 | 7 | 10 | 11 | 8 (8-10) | none |
| 30 | save | 180 | 18 | 24 | 28 | 22 (21-26) | none |
| 30 | history | 72 | 17 | 23 | 28 | 22 (21-23) | none |
| 30 | finish | 90 | 19 | 26 | 30 | 25 (24-27) | none |
| 30 | report check | 90 | 6 | 10 | 13 | 10 (10-13) | none |
| 30 | status | 515 | 14 | 24 | 35 | 22 (21-29) | none |
| 30 | session | 515 | 15 | 25 | 32 | 25 (21-31) | none |
| 30 | report read | 90 | 8 | 14 | 21 | 16 (9-18) | none |
| 40 | save | 180 | 16 | 22 | 28 | 20 (19-23) | none |
| 40 | history | 72 | 16 | 24 | 26 | 24 (21-24) | none |
| 40 | finish | 120 | 15 | 24 | 26 | 24 (23-25) | none |
| 40 | report check | 120 | 6 | 9 | 11 | 8 (8-9) | none |
| 40 | status | 740 | 13 | 26 | 35 | 25 (23-27) | none |
| 40 | session | 740 | 14 | 26 | 34 | 25 (22-28) | none |
| 40 | report read | 120 | 8 | 12 | 29 | 12 (11-13) | none |
| 60 | save | 180 | 15 | 22 | 26 | 21 (19-25) | none |
| 60 | history | 72 | 15 | 20 | 24 | 20 (16-23) | none |
| 60 | finish | 180 | 13 | 23 | 54 | 22 (19-24) | none |
| 60 | report check | 180 | 4 | 9 | 10 | 9 (8-9) | none |
| 60 | status | 1303 | 12 | 26 | 37 | 26 (24-30) | none |
| 60 | session | 1303 | 13 | 29 | 39 | 28 (25-33) | none |
| 60 | report read | 180 | 7 | 18 | 26 | 19 (14-20) | none |
| 80 | save | 180 | 15 | 23 | 30 | 23 (21-25) | none |
| 80 | history | 72 | 14 | 22 | 26 | 21 (19-22) | none |
| 80 | finish | 240 | 11 | 21 | 49 | 22 (18-24) | none |
| 80 | report check | 240 | 4 | 8 | 12 | 8 (6-10) | none |
| 80 | status | 1900 | 12 | 31 | 42 | 32 (25-33) | none |
| 80 | session | 1900 | 13 | 34 | 45 | 34 (29-36) | none |
| 80 | report read | 240 | 8 | 28 | 37 | 26 (23-28) | none |

## Reports and peaks

Peaks are the highest of any valid run. Reports per second counts completed reports over the time from the first finish to the last report outcome, failures included.

| level | valid runs | reports | failed reports | reports/s median (min-max) | finish to report p50 / p95 / max ms | threads in use | threads waiting | DB connections | provider calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 3/3 | 0 | 0 | 0 (0-0) | - | 2 | 0 | 2 | 0 |
| 10 | 3/3 | 30 | 0 | 1.12 (1.12-1.17) | 7200 / 7218 / 7222 | 4 | 0 | 4 | 0 |
| 20 | 3/3 | 60 | 0 | 1.42 (1.41-1.43) | 12278 / 12304 / 12321 | 6 | 0 | 6 | 0 |
| 30 | 3/3 | 90 | 0 | 1.38 (1.38-1.38) | 19879 / 19929 / 19945 | 10 | 0 | 9 | 0 |
| 40 | 3/3 | 120 | 0 | 1.26 (1.26-1.26) | 19891 / 29934 / 29951 | 12 | 0 | 8 | 0 |
| 60 | 3/3 | 180 | 0 | 1.43 (1.43-1.44) | 29916 / 39939 / 39971 | 14 | 0 | 8 | 0 |
| 80 | 3/3 | 240 | 0 | 1.54 (1.54-1.54) | 39897 / 49958 / 50012 | 23 | 0 | 12 | 0 |

## Queue mode

Cloud Tasks and Gemini were stand-ins. Queue settings from infra/variables.tf (queue and worker defaults) and infra/scheduler.tf (sweep). A repeat is a provider call after the first for one answer or one report.

| level | run | answer calls / answers / repeats | report calls / reports / repeats | API calls at once | worker calls at once | worker threads / DB connections | tasks sent / retried / dropped / twice / abandoned | requeued by sweep | queue emptied |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 1 | 0 / 0 / 0 | 0 / 0 / 0 | 0 of 20 | 0 of 10 | 0 / 0 | 0 / 0 / 0 / 0 / 0 | 0 | yes |
| 10 | 1 | 10 / 10 / 0 | 10 / 10 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 20 / 0 / 0 / 0 / 0 | 0 | yes |
| 20 | 1 | 20 / 20 / 0 | 20 / 20 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 40 / 0 / 0 / 0 / 0 | 0 | yes |
| 30 | 1 | 30 / 30 / 0 | 30 / 30 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 60 / 0 / 0 / 0 / 0 | 0 | yes |
| 40 | 1 | 40 / 40 / 0 | 40 / 40 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 80 / 0 / 0 / 0 / 0 | 0 | yes |
| 60 | 1 | 60 / 60 / 0 | 60 / 60 / 0 | 0 of 20 | 10 of 10 | 11 / 2 | 120 / 0 / 0 / 0 / 0 | 0 | yes |
| 80 | 1 | 80 / 80 / 0 | 80 / 80 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 160 / 0 / 0 / 0 / 0 | 0 | yes |
| 0 | 2 | 0 / 0 / 0 | 0 / 0 / 0 | 0 of 20 | 0 of 10 | 0 / 0 | 0 / 0 / 0 / 0 / 0 | 0 | yes |
| 10 | 2 | 10 / 10 / 0 | 10 / 10 / 0 | 0 of 20 | 10 of 10 | 11 / 2 | 20 / 0 / 0 / 0 / 0 | 0 | yes |
| 20 | 2 | 20 / 20 / 0 | 20 / 20 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 40 / 0 / 0 / 0 / 0 | 0 | yes |
| 30 | 2 | 30 / 30 / 0 | 30 / 30 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 60 / 0 / 0 / 0 / 0 | 0 | yes |
| 40 | 2 | 40 / 40 / 0 | 40 / 40 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 80 / 0 / 0 / 0 / 0 | 0 | yes |
| 60 | 2 | 60 / 60 / 0 | 60 / 60 / 0 | 0 of 20 | 10 of 10 | 11 / 2 | 120 / 0 / 0 / 0 / 0 | 0 | yes |
| 80 | 2 | 80 / 80 / 0 | 80 / 80 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 160 / 0 / 0 / 0 / 0 | 0 | yes |
| 0 | 3 | 0 / 0 / 0 | 0 / 0 / 0 | 0 of 20 | 0 of 10 | 0 / 0 | 0 / 0 / 0 / 0 / 0 | 0 | yes |
| 10 | 3 | 10 / 10 / 0 | 10 / 10 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 20 / 0 / 0 / 0 / 0 | 0 | yes |
| 20 | 3 | 20 / 20 / 0 | 20 / 20 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 40 / 0 / 0 / 0 / 0 | 0 | yes |
| 30 | 3 | 30 / 30 / 0 | 30 / 30 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 60 / 0 / 0 / 0 / 0 | 0 | yes |
| 40 | 3 | 40 / 40 / 0 | 40 / 40 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 80 / 0 / 0 / 0 / 0 | 0 | yes |
| 60 | 3 | 60 / 60 / 0 | 60 / 60 / 0 | 0 of 20 | 10 of 10 | 10 / 3 | 120 / 0 / 0 / 0 / 0 | 0 | yes |
| 80 | 3 | 80 / 80 / 0 | 80 / 80 / 0 | 0 of 20 | 10 of 10 | 11 / 2 | 160 / 0 / 0 / 0 / 0 | 0 | yes |

The latest any request had been sent: 55 ms after its scheduled time.

## Not measured

- Real sign-in is replaced. It makes a network call to Firebase that holds a thread.
- The client, the API and Postgres share one machine, so they compete for CPU and the network costs nothing.
- Gemini is simulated: its own limits and latency under load are not measured.
- Cloud Tasks is a local stand-in (scripts/load_test_api_tasks.py). Adding a task costs nothing, so no request waits for Cloud Tasks, and its real delivery is not measured.
- One API process and one worker process, each with one uvicorn worker. Cloud Run may run more of each.
