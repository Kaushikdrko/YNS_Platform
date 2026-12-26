# Staging load: test3-steady-1

- started (UTC): 2026-12-26T21:25:47+00:00
- ended (UTC): 2026-12-26T21:41:23+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- sign-in: Firebase ID tokens
- Gemini, as stated when run: simulated
- fake Gemini check: passed: a new interview's plan and a report were the fake provider's
- burst of finishes / spread, s: 0 / 10
- finishes a second: 0.5
- warm-up / window, s: 30 / 900
- saves / histories / new interviews a second: 5 / 2 / 0
- unscored answers in each finished interview: 6
- cold start: no
- waited without traffic: no
- seed: 1
- client commit: a6209ec
- client uncommitted changes: yes
- client machine: Apple M6, 12 CPUs, Darwin arm64
- client Python: 3.13.18

Finishes: 450. Reports ready: 450 (29.7 a minute: reports read within the measured window, over its length).
Finish to report ms (p50 / p95 / p99 / max): 8104 / 31080 / 51332 / 51592
First request: history, 352 ms

## Requests

Milliseconds from the scheduled send time, as p50 / p95 / p99 / max.

| endpoint | requests | successful, ms | errors | refused with 429 or 503, ms |
| --- | --- | --- | --- | --- |
| history | 1800 | 107 / 146 / 198 / 303 | none | - |
| save | 4500 | 112 / 188 / 213 / 351 | none | - |
| finish | 450 | 333 / 415 / 447 / 555 | none | - |
| report check | 450 | 92 / 119 / 151 / 199 | none | - |
| status | 1924 | 104 / 152 / 200 / 1107 | none | - |
| session | 1924 | 117 / 176 / 212 / 396 | none | - |
| report read | 450 | 100 / 144 / 203 / 286 | none | - |

## By minute

Minute 0 starts at the start time above.

| minute | finishes due | reports ready | save p95 ms | errors |
| --- | --- | --- | --- | --- |
| 0 | 15 | 0 | 164 | 0 |
| 1 | 30 | 40 | 159 | 0 |
| 2 | 30 | 31 | 195 | 0 |
| 3 | 30 | 30 | 189 | 0 |
| 4 | 30 | 30 | 196 | 0 |
| 5 | 30 | 30 | 189 | 0 |
| 6 | 30 | 30 | 193 | 0 |
| 7 | 30 | 30 | 184 | 0 |
| 8 | 30 | 30 | 194 | 0 |
| 9 | 30 | 30 | 184 | 0 |
| 10 | 30 | 30 | 189 | 0 |
| 11 | 30 | 30 | 187 | 0 |
| 12 | 30 | 30 | 190 | 0 |
| 13 | 30 | 30 | 183 | 0 |
| 14 | 30 | 30 | 178 | 0 |
| 15 | 15 | 19 | 194 | 0 |

## Database

Most connections, each at its own moment: 5 API, 17 worker, 24 in all. Most reports waiting: 23. Lost by an earlier run: 0.

The latest any request had been sent: 99 ms after its time.

## Not measured by the client

Read by scripts/staging_collect.py, or in Google's console between the start and end times above:

- Instance count over time, API and worker: Cloud Run, run.googleapis.com/container/instance_count.
- Queue depth and waiting time: Cloud Tasks, cloudtasks.googleapis.com/queue/depth and queue/task_attempt_delays.
- Time in Gemini (here simulated unless stated otherwise): the `ai_attempt` lines in Cloud Logging, or traces.
- Cost: the billing report for the day.

The client's own network is part of every time.
