# Staging load: test4-small-pool6-w4-2

- started (UTC): 2026-12-26T01:54:36+00:00
- ended (UTC): 2026-12-26T01:58:55+00:00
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

Finishes: 90. Reports ready: 90 (21.7 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 113677 / 237011 / 243097 / 243097
First request: history, 177 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 850 / 13392 / 17925 / 18409 | 1 x 500 | - |
| save | 300 | 1433 / 14248 / 19904 / 24710 | 1 x 500 | - |
| finish | 90 | 1250 / 2578 / 2773 / 2773 | none | - |
| report check | 90 | 1119 / 2017 / 2569 / 2569 | none | - |
| status | 1068 | 496 / 14149 / 19486 / 25247 | 7 x 500 | - |
| session | 1065 | 494 / 14388 / 18720 / 28216 | 8 x 500 | - |
| report read | 90 | 481 / 8583 / 14874 / 14874 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 7 | 11085 | 0 |
| 1 | 0 | 34 | 19904 | 17 |
| 2 | 0 | 41 | - | 0 |
| 3 | 0 | 1 | - | 0 |
| 4 | 0 | 7 | - | 0 |

## Database

Most connections, each at its own moment: 6 API, 16 worker, 24 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 54 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
