# Staging load: model-w2-fast-3

- started (UTC): 2026-12-27T00:16:12+00:00
- ended (UTC): 2026-12-27T00:17:22+00:00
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
- client commit: ea9a600
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 90. Reports ready: 90 (174.5 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 21052 / 21468 / 21812 / 21812
First request: history, 178 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 300 | 125 / 215 / 319 / 384 | none | - |
| history | 120 | 117 / 223 / 294 / 315 | none | - |
| finish | 90 | 271 / 478 / 570 / 570 | none | - |
| report check | 90 | 120 / 239 / 364 / 364 | none | - |
| status | 505 | 123 / 252 / 311 / 450 | none | - |
| session | 505 | 136 / 261 / 341 / 457 | none | - |
| report read | 90 | 107 / 202 / 276 / 276 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 90 | 212 | 0 |
| 1 | 0 | 0 | 215 | 0 |

## Database

Most connections, each at its own moment: 11 API, 6 worker, 21 in all. Most reports waiting: 77. Lost by an earlier run: 0.

The latest any request had been sent: 76 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
