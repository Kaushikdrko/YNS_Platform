# API load test: after-queue-tracing

- date: 2026-12-25T20:50:57+00:00
- commit: 065affd
- uncommitted changes: yes
- machine: Apple M6, 12 CPUs, Darwin arm64
- Python: 3.13.18
- provider: normal
- provider seconds: scoring 1.3-4.1, planning 3.9-4.6, report 2.2-2.6 (slow: x2.5; rate-limited: 30% get a 429)
- scoring mode: queue
- client: one for each student, connected before each run
- tracing: file
- uvicorn workers: 1 in the API, 1 in the worker
- thread limit: 40
- DB pool: 5 + 10 overflow, 30 s wait
- open file limit: 1048575
- seed: 1
- levels: [0, 80]
- runs per level: 1
- warm-up / window / class spread, s: 3 / 12 / 2
- saves / histories per second: 5 / 2
- queue: stand-in; QueueSettings(max_concurrent=10, per_second=5, max_attempts=6, min_backoff=10, max_backoff=300, max_doublings=4, request_timeout=90, sweep_seconds=120, worker_concurrency=10)
- shares delivered twice / dropped: 0 / 0
- trace file: .local-logs/after-queue-tracing.trace.jsonl, 3908832 bytes

Answer saving did not stall at any level tried (a stall is a median run p95 of successful saves over 300 ms).

Over twice idle (not a stall by itself): no level judged. Idle save p95, median of runs (min-max): 20 (20-20) ms.

Only the levels tested were measured, so the real threshold could lie between two of them.

## Latency

Milliseconds from the scheduled send time, pooled over valid runs, failed requests included. With few samples p99 is close to the maximum.

| level | endpoint | samples | p50 | p95 | p99 | run p95 median (min-max) | errors |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | save | 60 | 16 | 20 | 24 | 20 (20-20) | none |
| 0 | history | 24 | 14 | 19 | 21 | 19 (19-19) | none |
| 80 | save | 60 | 14 | 24 | 49 | 24 (24-24) | none |
| 80 | history | 24 | 13 | 18 | 22 | 18 (18-18) | none |
| 80 | finish | 80 | 11 | 20 | 26 | 20 (20-20) | none |
| 80 | report check | 80 | 4 | 8 | 15 | 8 (8-8) | none |
| 80 | status | 630 | 11 | 40 | 52 | 40 (40-40) | none |
| 80 | session | 630 | 13 | 42 | 57 | 42 (42-42) | none |
| 80 | report read | 80 | 11 | 23 | 27 | 23 (23-23) | none |

## Reports and peaks

Peaks are the highest of any valid run. Reports per second counts completed reports over the time from the first finish to the last report outcome, failures included.

| level | valid runs | reports | failed reports | reports/s median (min-max) | finish to report p50 / p95 / max ms | threads in use | threads waiting | DB connections | provider calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 1/1 | 0 | 0 | 0 (0-0) | - | 2 | 0 | 2 | 0 |
| 80 | 1/1 | 80 | 0 | 1.54 (1.54-1.54) | 39916 / 49925 / 49950 | 18 | 0 | 11 | 0 |

## Queue mode

Cloud Tasks and Gemini were stand-ins. Queue settings from infra/variables.tf (queue and worker defaults) and infra/scheduler.tf (sweep). A repeat is a provider call after the first for one answer or one report.

| level | run | answer calls / answers / repeats | report calls / reports / repeats | API calls at once | worker calls at once | worker threads / DB connections | tasks sent / retried / dropped / twice / abandoned | requeued by sweep | queue emptied |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 1 | 0 / 0 / 0 | 0 / 0 / 0 | 0 of 20 | 0 of 10 | 0 / 0 | 0 / 0 / 0 / 0 / 0 | 0 | yes |
| 80 | 1 | 80 / 80 / 0 | 80 / 80 / 0 | 0 of 20 | 10 of 10 | 10 / 2 | 160 / 0 / 0 / 0 / 0 | 0 | yes |

The latest any request had been sent: 8 ms after its scheduled time.

## Not measured

- Real sign-in is replaced. It makes a network call to Firebase that holds a thread.
- The client, the API and Postgres share one machine, so they compete for CPU and the network costs nothing.
- Gemini is simulated: its own limits and latency under load are not measured.
- Cloud Tasks is a local stand-in (scripts/load_test_api_tasks.py). Adding a task costs nothing, so no request waits for Cloud Tasks, and its real delivery is not measured.
- One API process and one worker process, each with one uvicorn worker. Cloud Run may run more of each.
