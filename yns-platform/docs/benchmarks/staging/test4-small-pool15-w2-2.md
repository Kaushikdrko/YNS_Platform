# Staging load: test4-small-pool15-w2-2

- started (UTC): 2026-12-26T02:25:14+00:00
- ended (UTC): 2026-12-26T02:30:15+00:00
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

Finishes: 90. Reports ready: 69 (14.2 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 146192 / 200156 / 289577 / 289577
First request: save, 205 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 300 | 8477 / 14538 / 18954 / 19392 | 117 x 500 | - |
| history | 120 | 4982 / 12200 / 13977 / 13977 | 30 x 500 | - |
| finish | 90 | 1341 / 2802 / 3070 / 3070 | 16 x 500 | - |
| report check | 74 | 1172 / 2450 / 2713 / 2713 | 14 x 500 | - |
| status | 1059 | 1162 / 10439 / 13496 / 16872 | 283 x 500 | - |
| session | 1054 | 1064 / 10722 / 13387 / 17592 | 250 x 500 | - |
| report read | 74 | 255 / 1950 / 2482 / 2482 | 5 x 500 | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 13587 | 409 |
| 1 | 0 | 6 | 14423 | 250 |
| 2 | 0 | 38 | - | 56 |
| 3 | 0 | 24 | - | 0 |
| 5 | 0 | 1 | - | 0 |

## Database

Most connections, each at its own moment: 11 API, 13 worker, 26 in all. Most reports waiting: 74. Lost by an earlier run: 0.

The latest any request had been sent: 61 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
