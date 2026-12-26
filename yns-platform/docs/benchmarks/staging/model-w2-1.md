# Staging load: model-w2-1

- started (UTC): 2026-12-26T20:36:23+00:00
- ended (UTC): 2026-12-26T20:37:33+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 90 / 10
- finishes a second: 0.0
- warm-up / window, s: 10 / 60
- saves / histories / new interviews a second: 5 / 2 / 0
- unscored answers in each finished interview: 1
- cold start: no
- waited without traffic: no
- seed: 1
- client commit: a6209ec
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 90. Reports ready: 90 (168.0 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 21615 / 22525 / 22640 / 22640
First request: history, 193 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 104 / 297 / 749 / 783 | none | - |
| save | 300 | 110 / 327 / 765 / 802 | none | - |
| finish | 90 | 337 / 895 / 977 / 977 | none | - |
| report check | 90 | 125 / 696 / 805 / 805 | none | - |
| status | 498 | 119 / 699 / 817 / 992 | none | - |
| session | 498 | 123 / 705 / 809 / 849 | none | - |
| report read | 90 | 93 / 491 / 708 / 708 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 90 | 327 | 0 |
| 1 | 0 | 0 | 209 | 0 |

## Database

Most connections, each at its own moment: 12 API, 7 worker, 21 in all. Most reports waiting: 75. Lost by an earlier run: 0.

The latest any request had been sent: 46 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
