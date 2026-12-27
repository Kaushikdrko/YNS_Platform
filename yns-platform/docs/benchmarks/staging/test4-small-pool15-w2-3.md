# Staging load: test4-small-pool15-w2-3

- started (UTC): 2026-12-26T02:30:33+00:00
- ended (UTC): 2026-12-26T02:35:55+00:00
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

Finishes: 90. Reports ready: 74 (14.2 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 141417 / 220170 / 302906 / 302906
First request: history, 191 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 120 | 323 / 2917 / 6667 / 10951 | 16 x 500 | - |
| save | 300 | 294 / 4106 / 8775 / 14119 | 48 x 500 | - |
| finish | 90 | 1558 / 3613 / 3858 / 3858 | 9 x 500 | - |
| report check | 81 | 1289 / 2572 / 2640 / 2640 | 19 x 500 | - |
| status | 1224 | 752 / 5581 / 9888 / 16111 | 251 x 500 | - |
| session | 1223 | 568 / 6752 / 11885 / 17888 | 245 x 500 | - |
| report read | 81 | 248 / 2486 / 9861 / 9861 | 7 x 500 | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 5 | 2656 | 269 |
| 1 | 0 | 12 | 10429 | 216 |
| 2 | 0 | 33 | - | 110 |
| 3 | 0 | 23 | - | 0 |
| 5 | 0 | 1 | - | 0 |

## Database

Most connections, each at its own moment: 11 API, 13 worker, 26 in all. Most reports waiting: 81. Lost by an earlier run: 0.

The latest any request had been sent: 50 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
