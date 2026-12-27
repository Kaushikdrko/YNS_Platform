# Staging load: test5-limit20-3

- started (UTC): 2026-12-26T19:22:36+00:00
- ended (UTC): 2026-12-26T19:26:16+00:00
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

Finishes: 180. Reports ready: 42 (7.0 a minute: reports read within the measured window, over its length).
Finish to report ms (p50 / p95 / p99 / max): 103523 / 162933 / 182149 / 182149
First request: history, 215 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| create | 3600 | 59736 / 60503 / 60931 / 61455 | 2272 x 429 | 41 / 56310 / 56605 / 56948 |
| save | 900 | 55496 / 56227 / 56583 / 56693 | 598 x 429 | 43 / 56305 / 56651 / 56890 |
| history | 360 | 55555 / 56203 / 56649 / 56666 | 229 x 429 | 44 / 56400 / 56554 / 56711 |
| finish | 180 | 55647 / 56371 / 56523 / 56523 | 116 x 429 | 44 / 56441 / 56705 / 56746 |
| report check | 64 | 55766 / 56035 / 56035 / 56035 | 48 x 429 | 40 / 56063 / 56302 / 56302 |
| status | 326 | 115 / 55951 / 56356 / 56356 | 265 x 429 | 40 / 55 / 55906 / 56236 |
| session | 291 | 115 / 42134 / 55826 / 55826 | 210 x 429 | 41 / 50 / 146 / 241 |
| report read | 52 | 99 / 149 / 13500 / 13500 | 22 x 429 | 39 / 46 / 48 / 48 |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 30 | 0 | 55839 | 177 |
| 1 | 60 | 0 | 56443 | 952 |
| 2 | 60 | 10 | 56196 | 1758 |
| 3 | 30 | 32 | 9239 | 873 |

## Database

Most connections, each at its own moment: 7 API, 6 worker, 15 in all. Most reports waiting: 7. Lost by an earlier run: 0.

The latest any request had been sent: 136 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
