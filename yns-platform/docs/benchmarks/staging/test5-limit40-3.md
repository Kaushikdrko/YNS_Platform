# Staging load: test5-limit40-3

- started (UTC): 2026-12-26T19:13:48+00:00
- ended (UTC): 2026-12-26T19:20:36+00:00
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

Finishes: 180. Reports ready: 180 (15.0 a minute: reports read within the measured window, over its length).
Finish to report ms (p50 / p95 / p99 / max): 205975 / 254401 / 260050 / 262620
First request: history, 223 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 900 | 285 / 5663 / 6819 / 7121 | none | - |
| history | 360 | 261 / 5036 / 6912 / 7031 | none | - |
| finish | 180 | 588 / 6075 / 7225 / 7273 | none | - |
| report check | 180 | 204 / 4851 / 6883 / 7076 | none | - |
| status | 3616 | 114 / 4565 / 6236 / 7177 | none | - |
| create | 3600 | 5321 / 10395 / 11854 / 12306 | 1867 x 503 ai_busy | 1206 / 6601 / 7763 / 8162 |
| session | 3590 | 122 / 4557 / 6361 / 7140 | none | - |
| report read | 180 | 100 / 3067 / 6021 / 6830 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 30 | 4 | 268 | 621 |
| 1 | 60 | 15 | 315 | 639 |
| 2 | 60 | 16 | 4606 | 595 |
| 3 | 30 | 21 | 6916 | 317 |
| 4 | 0 | 17 | - | 0 |
| 5 | 0 | 16 | - | 0 |
| 6 | 0 | 91 | - | 0 |

## Database

Most connections, each at its own moment: 10 API, 4 worker, 16 in all. Most reports waiting: 132. Lost by an earlier run: 0.

The latest any request had been sent: 147 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
