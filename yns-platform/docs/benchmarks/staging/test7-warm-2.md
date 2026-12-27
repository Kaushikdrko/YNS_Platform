# Staging load: test7-warm-2

- started (UTC): 2026-12-27T01:15:58+00:00
- ended (UTC): 2026-12-27T01:16:06+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 1 / 0
- finishes a second: 0.0
- warm-up / window, s: 0 / 60
- saves / histories / new interviews a second: 0 / 0 / 0
- unscored answers in each finished interview: 6
- cold start: no
- waited without traffic: no
- seed: 1
- client commit: ea9a600
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 1. Reports ready: 1 (7.0 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 8566 / 8566 / 8566 / 8566
First request: finish, 529 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| finish | 1 | 529 / 529 / 529 / 529 | none | - |
| report check | 1 | 120 / 120 / 120 / 120 | none | - |
| status | 4 | 141 / 201 / 201 / 201 | none | - |
| session | 4 | 154 / 203 / 203 / 203 | none | - |
| report read | 1 | 126 / 126 / 126 / 126 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 1 | 1 | - | 0 |

## Database

Most connections, each at its own moment: 2 API, 9 worker, 14 in all. Most reports waiting: 1. Lost by an earlier run: 0.

The latest any request had been sent: 33 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
