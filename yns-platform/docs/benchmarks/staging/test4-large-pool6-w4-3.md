# Staging load: test4-large-pool6-w4-3

- started (UTC): 2026-12-26T03:09:43+00:00
- ended (UTC): 2026-12-26T03:10:53+00:00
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

Finishes: 90. Reports ready: 90 (105.2 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 41303 / 41767 / 42205 / 42205
First request: history, 233 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 108 / 164 / 273 / 745 | none | - |
| save | 300 | 115 / 217 / 507 / 1144 | none | - |
| finish | 90 | 326 / 493 / 551 / 551 | none | - |
| report check | 90 | 108 / 232 / 291 / 291 | none | - |
| status | 709 | 109 / 259 / 384 / 715 | none | - |
| session | 709 | 121 / 253 / 458 / 1040 | none | - |
| report read | 90 | 98 / 172 / 450 / 450 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 81 | 237 | 0 |
| 1 | 0 | 9 | 176 | 0 |

## Database

Most connections, each at its own moment: 19 API, 13 worker, 34 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 52 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
