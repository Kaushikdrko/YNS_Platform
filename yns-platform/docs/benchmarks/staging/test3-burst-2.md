# Staging load: test3-burst-2

- started (UTC): 2026-12-27T00:53:24+00:00
- ended (UTC): 2026-12-27T00:55:40+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 90 / 10
- finishes a second: 0.0
- warm-up / window, s: 10 / 60
- saves / histories / new interviews a second: 5 / 2 / 0
- unscored answers in each finished interview: 6
- cold start: no
- waited without traffic: 962 s, connections still open: 10 API, 0 worker
- seed: 1
- client commit: ea9a600
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 90. Reports ready: 90 (42.7 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 113469 / 123081 / 123878 / 123878
First request: history, 258 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 114 / 311 / 794 / 1169 | none | - |
| save | 300 | 118 / 427 / 708 / 1155 | none | - |
| finish | 90 | 531 / 1432 / 1551 / 1551 | none | - |
| report check | 90 | 168 / 721 / 841 / 841 | none | - |
| status | 1361 | 110 / 499 / 890 / 1440 | none | - |
| session | 1361 | 115 / 422 / 932 / 1171 | none | - |
| report read | 90 | 97 / 165 / 191 / 191 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 427 | 0 |
| 1 | 0 | 0 | 140 | 0 |
| 2 | 0 | 90 | - | 0 |

## Database

Most connections, each at its own moment: 20 API, 11 worker, 24 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 46 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
