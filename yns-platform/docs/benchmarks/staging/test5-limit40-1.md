# Staging load: test5-limit40-1

- started (UTC): 2026-12-26T18:49:38+00:00
- ended (UTC): 2026-12-26T18:56:21+00:00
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

Finishes: 180. Reports ready: 180 (15.7 a minute: reports read within the measured window, over its length).
Finish to report ms (p50 / p95 / p99 / max): 203064 / 253708 / 254285 / 254912
First request: history, 192 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 900 | 130 / 351 / 670 / 1148 | none | - |
| history | 360 | 133 / 301 / 785 / 1283 | none | - |
| finish | 180 | 337 / 644 / 953 / 1327 | none | - |
| report check | 180 | 109 / 225 / 467 / 522 | none | - |
| status | 3871 | 104 / 231 / 399 / 1119 | none | - |
| create | 3600 | 5228 / 5454 / 5579 / 5937 | 1901 x 503 ai_busy | 1128 / 1268 / 1544 / 1882 |
| session | 3871 | 112 / 255 / 427 / 930 | none | - |
| report read | 180 | 94 / 165 / 445 / 490 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 30 | 4 | 536 | 608 |
| 1 | 60 | 16 | 241 | 632 |
| 2 | 60 | 18 | 366 | 640 |
| 3 | 30 | 16 | 327 | 316 |
| 4 | 0 | 16 | - | 0 |
| 5 | 0 | 16 | - | 0 |
| 6 | 0 | 94 | - | 0 |

## Database

Most connections, each at its own moment: 12 API, 4 worker, 18 in all. Most reports waiting: 133. Lost by an earlier run: 0.

The latest any request had been sent: 449 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
