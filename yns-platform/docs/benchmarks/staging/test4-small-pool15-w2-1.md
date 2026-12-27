# Staging load: test4-small-pool15-w2-1

- started (UTC): 2026-12-26T02:20:17+00:00
- ended (UTC): 2026-12-26T02:24:51+00:00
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
- seed: 1
- client commit: b5777f7
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 90. Reports ready: 75 (17.1 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 180600 / 247153 / 259272 / 259272
First request: history, 170 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 315 / 2610 / 3025 / 3122 | 8 x 500 | - |
| save | 300 | 339 / 2762 / 3136 / 3388 | 19 x 500 | - |
| finish | 90 | 2527 / 3550 / 3738 / 3738 | 1 x 500 | - |
| report check | 89 | 2093 / 2730 / 2965 / 2965 | 2 x 500 | - |
| status | 1549 | 1446 / 4834 / 8252 / 13236 | 282 x 500 | - |
| session | 1548 | 1283 / 4887 / 8211 / 14245 | 302 x 500 | - |
| report read | 89 | 499 / 5939 / 8729 / 8729 | 14 x 500 | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 1 | 2762 | 129 |
| 1 | 0 | 2 | 341 | 219 |
| 2 | 0 | 23 | - | 224 |
| 3 | 0 | 41 | - | 56 |
| 4 | 0 | 8 | - | 0 |

## Database

Most connections, each at its own moment: 15 API, 13 worker, 28 in all. Most reports waiting: 89. Lost by an earlier run: 0.

The latest any request had been sent: 74 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
