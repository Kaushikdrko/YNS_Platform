# Staging load: model-w2-3

- started (UTC): 2026-12-26T20:39:16+00:00
- ended (UTC): 2026-12-26T20:40:25+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 90 / 10
- finishes a second: 0.0
- warm-up / window, s: 10 / 60
- saves / histories / new interviews a second: 5 / 2 / 0
- unscored answers in each finished interview: 1
- cold start: no
- waited without traffic: no
- seed: 1
- client commit: a6209ec
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 90. Reports ready: 90 (131.2 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 31331 / 31877 / 32116 / 32116
First request: save, 171 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 114 / 280 / 408 / 525 | none | - |
| save | 300 | 118 / 249 / 389 / 442 | none | - |
| finish | 90 | 286 / 580 / 707 / 707 | none | - |
| report check | 90 | 114 / 276 / 378 / 378 | none | - |
| status | 576 | 112 / 338 / 439 / 667 | none | - |
| session | 576 | 132 / 346 / 469 / 671 | none | - |
| report read | 90 | 139 / 316 / 394 / 394 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 90 | 249 | 0 |
| 1 | 0 | 0 | 202 | 0 |

## Database

Most connections, each at its own moment: 15 API, 6 worker, 24 in all. Most reports waiting: 81. Lost by an earlier run: 0.

The latest any request had been sent: 57 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
