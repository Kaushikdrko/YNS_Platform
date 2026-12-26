# Staging load: test4-small-pool6-w4-1

- started (UTC): 2026-12-26T01:50:22+00:00
- ended (UTC): 2026-12-26T01:54:19+00:00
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

Finishes: 90. Reports ready: 90 (23.9 a minute: from the first finish to the last outcome, failures included).
Finish to report ms (p50 / p95 / p99 / max): 93538 / 148946 / 225963 / 225963
First request: history, 182 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| save | 300 | 795 / 25262 / 27025 / 34247 | none | - |
| history | 120 | 578 / 23139 / 25421 / 26454 | none | - |
| finish | 90 | 1178 / 2858 / 3414 / 3414 | none | - |
| report check | 90 | 1186 / 2376 / 3168 / 3168 | none | - |
| status | 839 | 685 / 20988 / 24489 / 31470 | none | - |
| session | 833 | 718 / 20573 / 25487 / 30591 | none | - |
| report read | 90 | 4013 / 18831 / 21258 / 21258 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 90 | 5 | 19329 | 0 |
| 1 | 0 | 69 | 27025 | 0 |
| 2 | 0 | 15 | - | 0 |
| 3 | 0 | 1 | - | 0 |

## Database

Most connections, each at its own moment: 6 API, 15 worker, 26 in all. Most reports waiting: 90. Lost by an earlier run: 0.

The latest any request had been sent: 54 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
