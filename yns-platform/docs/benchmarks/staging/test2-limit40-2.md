# Staging load: test2-limit40-2

- started (UTC): 2026-12-26T18:21:00+00:00
- ended (UTC): 2026-12-26T18:25:15+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 0 / 10
- finishes a second: 0.0
- warm-up / window, s: 10 / 240
- saves / histories / new interviews a second: 5 / 2 / 20
- unscored answers in each finished interview: 6
- cold start: no
- seed: 1
- client commit: 2fa3b5c
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 0. Reports ready: 0 (0.0 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): -
First request: history, 221 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 480 | 113 / 171 / 310 / 590 | none | - |
| save | 1200 | 118 / 171 / 269 / 665 | none | - |
| create | 4800 | 5180 / 5370 / 5452 / 5587 | 2520 x 503 ai_busy | 1116 / 1169 / 1281 / 1613 |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 173 | 611 |
| 1 | 0 | 0 | 167 | 631 |
| 2 | 0 | 0 | 178 | 638 |
| 3 | 0 | 0 | 166 | 628 |
| 4 | 0 | 0 | 233 | 99 |

## Database

Most connections, each at its own moment: 9 API, 0 worker, 12 in all. Most reports waiting: 0. Lost by an earlier run: 0.

The latest any request had been sent: 57 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
