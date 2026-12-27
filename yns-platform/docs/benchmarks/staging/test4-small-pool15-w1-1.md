# Staging load: test4-small-pool15-w1-1

- started (UTC): 2026-12-26T02:02:10+00:00
- ended (UTC): 2026-12-26T02:07:35+00:00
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

Finishes: 90. Reports ready: 81 (15.4 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 248832 / 277506 / 290196 / 290196
First request: save, 183 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 1513 / 6407 / 7609 / 7894 | none | - |
| save | 300 | 1837 / 7797 / 8757 / 9590 | none | - |
| finish | 90 | 1423 / 3781 / 3972 / 3972 | none | - |
| report check | 90 | 1519 / 2900 / 3005 / 3005 | none | - |
| status | 2204 | 1243 / 6009 / 7963 / 10316 | 24 x 500 | - |
| session | 2204 | 1248 / 6233 / 8185 / 10235 | 34 x 500 | - |
| report read | 85 | 768 / 1726 / 6844 / 6844 | 4 x 500 | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 3256 | 0 |
| 1 | 0 | 1 | 8860 | 12 |
| 2 | 0 | 2 | - | 7 |
| 3 | 0 | 2 | - | 18 |
| 4 | 0 | 75 | - | 25 |
| 5 | 0 | 1 | - | 0 |

## Database

Most connections, each at its own moment: 15 API, 9 worker, 28 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 57 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
