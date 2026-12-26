# Staging load: test2-limit80-2

- started (UTC): 2026-12-26T18:15:51+00:00
- ended (UTC): 2026-12-26T18:20:06+00:00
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
First request: history, 206 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 480 | 105 / 142 / 253 / 725 | none | - |
| save | 1200 | 111 / 147 / 268 / 999 | none | - |
| create | 4800 | 5204 / 5353 / 5422 / 6079 | 2031 x 503 ai_busy | 1107 / 1142 / 1259 / 1933 |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 150 | 33 |
| 1 | 0 | 0 | 158 | 633 |
| 2 | 0 | 0 | 138 | 631 |
| 3 | 0 | 0 | 145 | 629 |
| 4 | 0 | 0 | 175 | 105 |

## Database

Most connections, each at its own moment: 19 API, 0 worker, 23 in all. Most reports waiting: 0. Lost by an earlier run: 0.

The latest any request had been sent: 66 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
