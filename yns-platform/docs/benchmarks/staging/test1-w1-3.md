# Staging load: test1-w1-3

- started (UTC): 2026-12-26T02:50:49+00:00
- ended (UTC): 2026-12-26T02:54:02+00:00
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

Finishes: 90. Reports ready: 90 (29.4 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 165729 / 174583 / 175277 / 175277
First request: save, 176 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 117 / 953 / 2167 / 16630 | none | - |
| save | 300 | 115 / 984 / 2163 / 15946 | none | - |
| finish | 90 | 612 / 1812 / 16804 / 16804 | none | - |
| report check | 90 | 221 / 1001 / 1099 / 1099 | none | - |
| status | 1795 | 109 / 707 / 1545 / 16614 | none | - |
| session | 1781 | 117 / 598 / 1755 / 16717 | none | - |
| report read | 90 | 100 / 192 / 275 / 275 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 984 | 0 |
| 1 | 0 | 2 | 204 | 0 |
| 2 | 0 | 38 | - | 0 |
| 3 | 0 | 50 | - | 0 |

## Database

Most connections, each at its own moment: 19 API, 5 worker, 27 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 839 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
