# Staging load: test4-small-pool15-w1-2

- started (UTC): 2026-12-26T02:09:39+00:00
- ended (UTC): 2026-12-26T02:15:00+00:00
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

Finishes: 90. Reports ready: 87 (16.8 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 178166 / 188762 / 195683 / 195683
First request: history, 201 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 300 | 204 / 2353 / 2995 / 3198 | none | - |
| history | 120 | 192 / 2138 / 2646 / 2849 | none | - |
| finish | 90 | 1233 / 3376 / 3491 / 3491 | none | - |
| report check | 90 | 1715 / 2202 / 2473 / 2473 | none | - |
| status | 1820 | 237 / 2087 / 2657 / 3220 | 3 x 500 | - |
| session | 1820 | 258 / 2134 / 2770 / 4056 | 3 x 500 | - |
| report read | 89 | 744 / 2540 / 3500 / 3500 | 2 x 500 | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 0 | 2353 | 0 |
| 1 | 0 | 3 | 258 | 0 |
| 2 | 0 | 7 | - | 0 |
| 3 | 0 | 77 | - | 8 |

## Database

Most connections, each at its own moment: 15 API, 7 worker, 25 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 69 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
