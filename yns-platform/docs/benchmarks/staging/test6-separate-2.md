# Staging load: test6-separate-2

- started (UTC): 2026-12-26T20:51:14+00:00
- ended (UTC): 2026-12-26T20:54:37+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 50 / 10
- finishes a second: 0.0
- warm-up / window, s: 10 / 60
- saves / histories / new interviews a second: 5 / 2 / 0
- unscored answers in each finished interview: 6
- cold start: no
- waited without traffic: no
- seed: 1
- client commit: a6209ec
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 50. Reports ready: 50 (15.6 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 92069 / 172640 / 182913 / 182913
First request: save, 170 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 109 / 182 / 225 / 291 | none | - |
| save | 300 | 113 / 182 / 234 / 286 | none | - |
| finish | 50 | 348 / 542 / 621 / 621 | none | - |
| report check | 50 | 108 / 238 / 307 / 307 | none | - |
| status | 669 | 106 / 178 / 294 / 408 | none | - |
| session | 669 | 112 / 183 / 297 / 419 | none | - |
| report read | 50 | 98 / 159 / 181 / 181 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 50 | 10 | 178 | 0 |
| 1 | 0 | 20 | 205 | 0 |
| 2 | 0 | 13 | - | 0 |
| 3 | 0 | 7 | - | 0 |

## Database

Most connections, each at its own moment: 7 API, 4 worker, 13 in all. Most reports waiting: 48. Lost by an earlier run: 0.

The latest any request had been sent: 75 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
