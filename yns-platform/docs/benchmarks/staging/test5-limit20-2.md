# Staging load: test5-limit20-2

- started (UTC): 2026-12-26T19:09:16+00:00
- ended (UTC): 2026-12-26T19:12:59+00:00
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

Finishes: 180. Reports ready: 44 (6.3 a minute: reports read within the measured window, over its length).
Finish to report ms (p50 / p95 / p99 / max): 106737 / 169275 / 177531 / 177531
First request: history, 280 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| create | 3600 | 59575 / 60476 / 60768 / 60973 | 2277 x 429 | 42 / 56286 / 56578 / 57046 |
| history | 360 | 55397 / 56372 / 56495 / 56700 | 233 x 429 | 45 / 56301 / 56402 / 56443 |
| save | 900 | 55219 / 56231 / 56435 / 56656 | 596 x 429 | 44 / 56247 / 56505 / 56905 |
| finish | 180 | 55816 / 56552 / 56696 / 56696 | 120 x 429 | 46 / 56389 / 56559 / 56680 |
| report check | 60 | 48102 / 56667 / 56667 / 56667 | 43 x 429 | 41 / 56447 / 56619 / 56619 |
| status | 325 | 121 / 53964 / 55683 / 55683 | 261 x 429 | 41 / 46 / 86 / 55997 |
| session | 298 | 124 / 42140 / 55392 / 55392 | 214 x 429 | 41 / 47 / 94 / 240 |
| report read | 49 | 106 / 156 / 338 / 338 | 16 x 429 | 39 / 240 / 240 / 240 |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 30 | 0 | 55918 | 213 |
| 1 | 60 | 0 | 56305 | 940 |
| 2 | 60 | 8 | 55906 | 1773 |
| 3 | 30 | 36 | 203 | 834 |

## Database

Most connections, each at its own moment: 8 API, 6 worker, 15 in all. Most reports waiting: 7. Lost by an earlier run: 0.

The latest any request had been sent: 441 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
