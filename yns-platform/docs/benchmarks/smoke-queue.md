# API load test: smoke-queue

- date: 2026-12-25T19:58:26+00:00
- commit: 41b17c5
- uncommitted changes: yes
- machine: Apple M6, 12 CPUs, Darwin arm64
- Python: 3.13.18
- provider: normal
- provider seconds: scoring 1.3-4.1, planning 3.9-4.6, report 2.2-2.6 (slow: x2.5; rate-limited: 30% get a 429)
- scoring mode: queue
- client: connections opened before each run
- tracing: off
- uvicorn workers: 1 in the API, 1 in the worker
- thread limit: 40
- DB pool: 5 + 10 overflow, 30 s wait
- open file limit: 1048575
- seed: 1
- levels: [0, 5]
- runs per level: 1
- warm-up / window / class spread, s: 3 / 5 / 2
- saves / histories per second: 5 / 2
- queue: stand-in; QueueSettings(max_concurrent=10, per_second=5, max_attempts=6, min_backoff=10, max_backoff=300, max_doublings=4, request_timeout=90, sweep_seconds=120, worker_concurrency=10)
- shares delivered twice / dropped: 0 / 0

Answer saving did not stall at any level tried (a stall is a median run p95 of successful saves over 300 ms).

Over twice idle (not a stall by itself): no level judged. Idle save p95, median of runs (min-max): 23 (23-23) ms.

Only the levels tested were measured, so the real threshold could lie between two of them.

## Latency

Milliseconds from the scheduled send time, pooled over valid runs, failed requests included. With few samples p99 is close to the maximum.

| level | endpoint | samples | p50 | p95 | p99 | run p95 median (min-max) | errors |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | save | 25 | 17 | 23 | 30 | 23 (23-23) | none |
| 0 | history | 10 | 17 | 28 | 28 | 28 (28-28) | none |
| 5 | save | 25 | 17 | 22 | 23 | 22 (22-22) | none |
| 5 | history | 10 | 16 | 20 | 20 | 20 (20-20) | none |
| 5 | finish | 5 | 21 | 28 | 28 | 28 (28-28) | none |
| 5 | report check | 5 | 8 | 12 | 12 | 12 (12-12) | none |
| 5 | status | 20 | 14 | 17 | 19 | 17 (17-17) | none |
| 5 | session | 20 | 15 | 19 | 24 | 19 (19-19) | none |
| 5 | report read | 5 | 7 | 8 | 8 | 8 (8-8) | none |

## Reports and peaks

Peaks are the highest of any valid run. Reports per second counts completed reports over the time from the first finish to the last report outcome, failures included.

| level | valid runs | reports | failed reports | reports/s median (min-max) | finish to report p50 / p95 / max ms | threads in use | threads waiting | DB connections | provider calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 1/1 | 0 | 0 | 0 (0-0) | - | 2 | 0 | 2 | 0 |
| 5 | 1/1 | 5 | 0 | 0.58 (0.58-0.58) | 7211 / 7220 / 7220 | 2 | 0 | 2 | 0 |

## Queue mode

Cloud Tasks and Gemini were stand-ins. Queue settings from infra/variables.tf (queue and worker defaults) and infra/scheduler.tf (sweep). A repeat is a provider call after the first for one answer or one report.

| level | run | answer calls / answers / repeats | report calls / reports / repeats | API calls at once | worker calls at once | worker threads / DB connections | tasks sent / retried / dropped / twice / abandoned | requeued by sweep | queue emptied |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 1 | 0 / 0 / 0 | 0 / 0 / 0 | 0 of 20 | 0 of 10 | 0 / 0 | 0 / 0 / 0 / 0 / 0 | 0 | yes |
| 5 | 1 | 5 / 5 / 0 | 5 / 5 / 0 | 0 of 20 | 5 of 10 | 5 / 2 | 10 / 0 / 0 / 0 / 0 | 0 | yes |

The latest any request had been sent: 13 ms after its scheduled time.

## Not measured

- Real sign-in is replaced. It makes a network call to Firebase that holds a thread.
- The client, the API and Postgres share one machine, so they compete for CPU and the network costs nothing.
- Gemini is simulated: its own limits and latency under load are not measured.
- Cloud Tasks is a local stand-in (scripts/load_test_api_tasks.py). Adding a task costs nothing, so no request waits for Cloud Tasks, and its real delivery is not measured.
- One API process and one worker process, each with one uvicorn worker. Cloud Run may run more of each.
