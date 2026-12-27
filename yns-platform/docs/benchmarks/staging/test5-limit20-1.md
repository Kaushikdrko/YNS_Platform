# Staging load: test5-limit20-1

- started (UTC): 2026-12-26T18:57:07+00:00
- ended (UTC): 2026-12-26T19:00:45+00:00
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

Finishes: 180. Reports ready: 40 (9.0 a minute: reports read within the measured window, over its length).
Finish to report ms (p50 / p95 / p99 / max): 104804 / 159093 / 187483 / 187483
First request: history, 215 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| create | 3600 | 58092 / 58840 / 59094 / 59562 | 2284 x 429 | 45 / 54698 / 55045 / 55391 |
| save | 900 | 53932 / 54696 / 55010 / 55089 | 599 x 429 | 46 / 54670 / 55064 / 55364 |
| history | 360 | 52430 / 54579 / 54757 / 54787 | 239 x 429 | 46 / 54778 / 55073 / 55399 |
| finish | 180 | 53668 / 54737 / 54836 / 54836 | 124 x 429 | 48 / 54745 / 54965 / 55075 |
| report check | 56 | 54130 / 54659 / 54659 / 54659 | 40 x 429 | 42 / 54660 / 54677 / 54677 |
| status | 271 | 130 / 53841 / 54821 / 54821 | 220 x 429 | 42 / 64 / 288 / 54606 |
| session | 248 | 127 / 37064 / 54604 / 54604 | 190 x 429 | 43 / 81 / 151 / 165 |
| report read | 45 | 105 / 205 / 52891 / 52891 | 16 x 429 | 41 / 46 / 46 / 46 |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 30 | 0 | 54292 | 241 |
| 1 | 60 | 1 | 54825 | 963 |
| 2 | 60 | 9 | 54312 | 1801 |
| 3 | 30 | 30 | 505 | 707 |

## Database

Most connections, each at its own moment: 9 API, 6 worker, 15 in all. Most reports waiting: 7. Lost by an earlier run: 0.

The latest any request had been sent: 69 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
