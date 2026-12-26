# Staging load: test4-small-pool15-w1-3

- started (UTC): 2026-12-26T02:15:38+00:00
- ended (UTC): 2026-12-26T02:18:58+00:00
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

Finishes: 90. Reports ready: 90 (28.5 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 170032 / 180444 / 181028 / 181028
First request: history, 179 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 120 / 1817 / 1938 / 2200 | none | - |
| save | 300 | 128 / 1935 / 2003 / 2202 | none | - |
| finish | 90 | 1337 / 2487 / 2729 / 2729 | none | - |
| report check | 90 | 1545 / 2002 / 2067 / 2067 | none | - |
| status | 1806 | 130 / 1762 / 2021 / 2157 | none | - |
| session | 1806 | 136 / 1391 / 1963 / 2337 | none | - |
| report read | 90 | 109 / 203 / 287 / 287 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 1935 | 0 |
| 1 | 0 | 2 | 158 | 0 |
| 2 | 0 | 15 | - | 0 |
| 3 | 0 | 73 | - | 0 |

## Database

Most connections, each at its own moment: 15 API, 5 worker, 23 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 141 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
