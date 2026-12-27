# Staging load: model-w2-fast-1

- started (UTC): 2026-12-27T00:13:19+00:00
- ended (UTC): 2026-12-27T00:14:29+00:00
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
- client commit: ea9a600
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 90. Reports ready: 90 (121.5 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 31377 / 32397 / 35767 / 35767
First request: save, 171 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 111 / 351 / 721 / 6762 | none | - |
| save | 300 | 120 / 374 / 667 / 9601 | none | - |
| finish | 90 | 443 / 854 / 9511 / 9511 | none | - |
| report check | 90 | 173 / 480 / 9562 / 9562 | none | - |
| status | 574 | 123 / 474 / 6629 / 9508 | none | - |
| session | 561 | 130 / 486 / 6872 / 12213 | none | - |
| report read | 90 | 106 / 240 / 311 / 311 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 90 | 374 | 0 |
| 1 | 0 | 0 | 212 | 0 |

## Database

Most connections, each at its own moment: 12 API, 6 worker, 19 in all. Most reports waiting: 82. Lost by an earlier run: 0.

The latest any request had been sent: 43 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
