# Staging load: test4-small-pool6-w2-3

- started (UTC): 2026-12-26T01:46:10+00:00
- ended (UTC): 2026-12-26T01:48:53+00:00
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

Finishes: 90. Reports ready: 90 (35.3 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 139205 / 144265 / 146024 / 146024
First request: history, 189 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 300 | 18330 / 24415 / 26157 / 27846 | none | - |
| history | 120 | 17432 / 21239 / 22213 / 23673 | none | - |
| finish | 90 | 6852 / 18042 / 26349 / 26349 | none | - |
| report check | 90 | 14495 / 18149 / 20290 / 20290 | none | - |
| status | 682 | 7425 / 21420 / 25527 / 34721 | none | - |
| session | 652 | 6115 / 21076 / 25177 / 29793 | none | - |
| report read | 90 | 1732 / 18839 / 21008 / 21008 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 23394 | 0 |
| 1 | 0 | 10 | 26157 | 0 |
| 2 | 0 | 80 | - | 0 |

## Database

Most connections, each at its own moment: 6 API, 12 worker, 22 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 65 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
