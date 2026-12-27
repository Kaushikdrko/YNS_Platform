# Staging load: test2-limit40-3

- started (UTC): 2026-12-26T18:36:26+00:00
- ended (UTC): 2026-12-26T18:40:41+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 0 / 10
- finishes a second: 0.0
- warm-up / window, s: 10 / 240
- saves / histories / new interviews a second: 5 / 2 / 20
- unscored answers in each finished interview: 6
- cold start: no
- seed: 1
- client commit: 2fa3b5c
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 0. Reports ready: 0 (0.0 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): -
First request: save, 240 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 1200 | 122 / 381 / 975 / 17048 | none | - |
| history | 480 | 120 / 304 / 625 / 1367 | none | - |
| create | 4800 | 5187 / 5456 / 5971 / 21312 | 2224 x 503 ai_busy | 1120 / 1338 / 1815 / 2449 |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 284 | 610 |
| 1 | 0 | 0 | 792 | 629 |
| 2 | 0 | 0 | 524 | 640 |
| 3 | 0 | 0 | 178 | 368 |
| 4 | 0 | 0 | 137 | 57 |

## Database

Most connections, each at its own moment: 11 API, 0 worker, 14 in all. Most reports waiting: 0. Lost by an earlier run: 0.

The latest any request had been sent: 51 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
