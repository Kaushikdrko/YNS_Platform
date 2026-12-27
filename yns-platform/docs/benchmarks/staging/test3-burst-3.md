# Staging load: test3-burst-3

- started (UTC): 2026-12-27T01:11:59+00:00
- ended (UTC): 2026-12-27T01:14:12+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 90 / 10
- finishes a second: 0.0
- warm-up / window, s: 10 / 60
- saves / histories / new interviews a second: 5 / 2 / 0
- unscored answers in each finished interview: 6
- cold start: no
- waited without traffic: 963 s, connections still open: 10 API, 0 worker
- seed: 1
- client commit: ea9a600
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 90. Reports ready: 90 (44.2 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 112360 / 112950 / 113530 / 113530
First request: history, 219 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 111 / 264 / 356 / 377 | none | - |
| save | 300 | 112 / 192 / 420 / 567 | none | - |
| finish | 90 | 381 / 725 / 898 / 898 | none | - |
| report check | 90 | 135 / 310 / 440 / 440 | none | - |
| status | 1350 | 109 / 245 / 404 / 585 | none | - |
| session | 1350 | 116 / 255 / 398 / 597 | none | - |
| report read | 90 | 104 / 170 / 232 / 232 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 217 | 0 |
| 1 | 0 | 0 | 157 | 0 |
| 2 | 0 | 90 | - | 0 |

## Database

Most connections, each at its own moment: 13 API, 15 worker, 28 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 41 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
