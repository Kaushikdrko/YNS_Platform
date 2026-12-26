# Staging load: test5-limit40-2

- started (UTC): 2026-12-26T19:01:46+00:00
- ended (UTC): 2026-12-26T19:08:31+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 0 / 10
- finishes a second: 1.0
- warm-up / window, s: 30 / 180
- saves / histories / new interviews a second: 5 / 2 / 20
- unscored answers in each finished interview: 6
- cold start: no
- seed: 1
- client commit: 2fa3b5c
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 180. Reports ready: 180 (14.7 a minute: reports read within the measured window, over its length).
Finish to report ms (p50 / p95 / p99 / max): 204275 / 248690 / 251602 / 255314
First request: history, 221 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 360 | 127 / 1576 / 4257 / 4403 | none | - |
| save | 900 | 127 / 1864 / 4327 / 4667 | none | - |
| finish | 180 | 361 / 3888 / 4400 / 4975 | none | - |
| report check | 180 | 107 / 1689 / 4425 / 4457 | none | - |
| status | 3809 | 110 / 1254 / 4154 / 4645 | none | - |
| create | 3600 | 5264 / 7056 / 9335 / 9564 | 1873 x 503 ai_busy | 1123 / 3110 / 5272 / 5590 |
| session | 3805 | 119 / 1123 / 4021 / 4729 | none | - |
| report read | 180 | 99 / 239 / 2177 / 2670 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 30 | 4 | 194 | 642 |
| 1 | 60 | 15 | 253 | 633 |
| 2 | 60 | 19 | 254 | 631 |
| 3 | 30 | 15 | 4337 | 295 |
| 4 | 0 | 20 | - | 0 |
| 5 | 0 | 16 | - | 0 |
| 6 | 0 | 91 | - | 0 |

## Database

Most connections, each at its own moment: 10 API, 5 worker, 16 in all. Most reports waiting: 133. Lost by an earlier run: 0.

The latest any request had been sent: 96 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
