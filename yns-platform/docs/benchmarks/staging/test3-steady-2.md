# Staging load: test3-steady-2

- started (UTC): 2026-12-26T21:58:28+00:00
- ended (UTC): 2026-12-26T22:14:05+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 0 / 10
- finishes a second: 0.5
- warm-up / window, s: 30 / 900
- saves / histories / new interviews a second: 5 / 2 / 0
- unscored answers in each finished interview: 6
- cold start: no
- waited without traffic: no
- seed: 1
- client commit: a6209ec
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 450. Reports ready: 450 (29.7 a minute: reports read within the measured window, over its length).
Finish to report ms (p50 / p95 / p99 / max): 8327 / 32061 / 51986 / 55650
First request: history, 343 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 4500 | 139 / 394 / 1929 / 18236 | none | - |
| history | 1800 | 131 / 403 / 1898 / 17735 | none | - |
| finish | 450 | 396 / 814 / 3647 / 17457 | none | - |
| report check | 450 | 112 / 321 / 1101 / 2945 | none | - |
| status | 1902 | 135 / 400 / 1213 / 17139 | none | - |
| session | 1902 | 154 / 487 / 2252 / 19277 | none | - |
| report read | 450 | 126 / 717 / 2735 / 3293 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 15 | 0 | 212 | 0 |
| 1 | 30 | 34 | 3998 | 0 |
| 2 | 30 | 37 | 1005 | 0 |
| 3 | 30 | 30 | 554 | 0 |
| 4 | 30 | 30 | 341 | 0 |
| 5 | 30 | 30 | 208 | 0 |
| 6 | 30 | 30 | 219 | 0 |
| 7 | 30 | 30 | 206 | 0 |
| 8 | 30 | 30 | 205 | 0 |
| 9 | 30 | 30 | 198 | 0 |
| 10 | 30 | 30 | 196 | 0 |
| 11 | 30 | 30 | 207 | 0 |
| 12 | 30 | 30 | 200 | 0 |
| 13 | 30 | 30 | 211 | 0 |
| 14 | 30 | 30 | 207 | 0 |
| 15 | 15 | 19 | 208 | 0 |

## Database

Most connections, each at its own moment: 9 API, 12 worker, 22 in all. Most reports waiting: 24. Lost by an earlier run: 0.

The latest any request had been sent: 92 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
