# Staging load: test1-w4-1

- started (UTC): 2026-12-26T03:01:41+00:00
- ended (UTC): 2026-12-26T03:03:04+00:00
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

Finishes: 90. Reports ready: 90 (74.4 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 62159 / 63661 / 72027 / 72027
First request: history, 181 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 110 / 287 / 1116 / 1135 | none | - |
| save | 300 | 117 / 218 / 1014 / 1572 | none | - |
| finish | 90 | 374 / 1777 / 1898 / 1898 | none | - |
| report check | 90 | 123 / 871 / 1248 / 1248 | none | - |
| status | 897 | 112 / 440 / 1339 / 1635 | none | - |
| session | 897 | 122 / 438 / 1381 / 1660 | none | - |
| report read | 90 | 102 / 149 / 166 / 166 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 2 | 208 | 0 |
| 1 | 0 | 88 | 387 | 0 |

## Database

Most connections, each at its own moment: 22 API, 22 worker, 42 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 57 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
