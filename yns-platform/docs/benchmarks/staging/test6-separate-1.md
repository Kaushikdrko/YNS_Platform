# Staging load: test6-separate-1

- started (UTC): 2026-12-26T20:47:44+00:00
- ended (UTC): 2026-12-26T20:50:58+00:00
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

Finishes: 50. Reports ready: 50 (16.4 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 101950 / 172760 / 172993 / 172993
First request: save, 184 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 300 | 118 / 185 / 286 / 450 | none | - |
| history | 120 | 113 / 165 / 248 / 258 | none | - |
| finish | 50 | 399 / 660 / 819 / 819 | none | - |
| report check | 50 | 113 / 264 / 350 / 350 | none | - |
| status | 670 | 110 / 205 / 278 / 385 | none | - |
| session | 670 | 117 / 215 / 331 / 493 | none | - |
| report read | 50 | 102 / 141 / 214 / 214 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 50 | 10 | 200 | 0 |
| 1 | 0 | 18 | 146 | 0 |
| 2 | 0 | 16 | - | 0 |
| 3 | 0 | 6 | - | 0 |

## Database

Most connections, each at its own moment: 7 API, 4 worker, 13 in all. Most reports waiting: 49. Lost by an earlier run: 0.

The latest any request had been sent: 42 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
