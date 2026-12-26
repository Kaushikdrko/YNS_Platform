# Staging load: test4-small-pool6-w2-1

- started (UTC): 2026-12-26T01:40:14+00:00
- ended (UTC): 2026-12-26T01:42:45+00:00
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

Finishes: 90. Reports ready: 90 (38.3 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 130616 / 133253 / 134769 / 134769
First request: history, 183 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 302 / 1872 / 2123 / 2211 | none | - |
| save | 300 | 297 / 2030 / 2512 / 3631 | none | - |
| finish | 90 | 1581 / 2996 / 3386 / 3386 | none | - |
| report check | 90 | 1242 / 2541 / 3164 / 3164 | none | - |
| status | 1435 | 258 / 1878 / 2597 / 3757 | none | - |
| session | 1435 | 255 / 1573 / 2366 / 3942 | none | - |
| report read | 90 | 294 / 597 / 1047 / 1047 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 2030 | 0 |
| 1 | 0 | 1 | 756 | 0 |
| 2 | 0 | 89 | - | 0 |

## Database

Most connections, each at its own moment: 6 API, 7 worker, 17 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 142 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
