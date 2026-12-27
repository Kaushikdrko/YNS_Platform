# Staging load: test3-burst-1

- started (UTC): 2026-12-27T00:34:56+00:00
- ended (UTC): 2026-12-27T00:37:02+00:00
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
- waited without traffic: 963 s, connections still open: 2 API, 0 worker
- seed: 1
- client commit: ea9a600
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 90. Reports ready: 90 (46.5 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 106632 / 109809 / 110766 / 110766
First request: history, 218 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 115 / 1634 / 2828 / 2975 | none | - |
| save | 300 | 119 / 1842 / 2976 / 3623 | none | - |
| finish | 90 | 1482 / 3478 / 3769 / 3769 | none | - |
| report check | 90 | 763 / 2522 / 2840 / 2840 | none | - |
| status | 1260 | 113 / 1472 / 2709 / 3092 | none | - |
| session | 1251 | 119 / 1085 / 2661 / 3345 | none | - |
| report read | 90 | 104 / 1183 / 1263 / 1263 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 1842 | 0 |
| 1 | 0 | 32 | 136 | 0 |
| 2 | 0 | 58 | - | 0 |

## Database

Most connections, each at its own moment: 25 API, 13 worker, 32 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 51 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
