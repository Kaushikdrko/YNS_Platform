# Staging load: test1-w1-1

- started (UTC): 2026-12-26T02:43:12+00:00
- ended (UTC): 2026-12-26T02:46:58+00:00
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

Finishes: 90. Reports ready: 90 (25.0 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 195852 / 197857 / 205774 / 205774
First request: history, 171 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 108 / 840 / 1329 / 1422 | none | - |
| save | 300 | 116 / 903 / 1436 / 1911 | none | - |
| finish | 90 | 847 / 2225 / 2405 / 2405 | none | - |
| report check | 90 | 481 / 1409 / 1725 / 1725 | none | - |
| status | 2044 | 104 / 932 / 1589 / 2030 | none | - |
| session | 2044 | 113 / 684 / 1527 / 1974 | none | - |
| report read | 90 | 96 / 121 / 156 / 156 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 903 | 0 |
| 1 | 0 | 0 | 132 | 0 |
| 2 | 0 | 1 | - | 0 |
| 3 | 0 | 89 | - | 0 |

## Database

Most connections, each at its own moment: 24 API, 5 worker, 31 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 48 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
