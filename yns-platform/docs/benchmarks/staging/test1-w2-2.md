# Staging load: test1-w2-2

- started (UTC): 2026-12-26T02:57:00+00:00
- ended (UTC): 2026-12-26T02:58:42+00:00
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
- seed: 1
- client commit: b5777f7
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 90. Reports ready: 90 (59.0 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 81682 / 82256 / 82497 / 82497
First request: save, 167 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 300 | 113 / 189 / 313 / 429 | none | - |
| history | 120 | 108 / 201 / 267 / 469 | none | - |
| finish | 90 | 331 / 583 / 894 / 894 | none | - |
| report check | 90 | 114 / 288 / 424 / 424 | none | - |
| status | 1062 | 103 / 200 / 282 / 468 | none | - |
| session | 1062 | 114 / 212 / 317 / 538 | none | - |
| report read | 90 | 93 / 126 / 194 / 194 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 2 | 178 | 0 |
| 1 | 0 | 88 | 184 | 0 |

## Database

Most connections, each at its own moment: 18 API, 9 worker, 30 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 47 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
