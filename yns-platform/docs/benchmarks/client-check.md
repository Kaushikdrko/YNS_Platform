# API load test: client-check

- date: 2026-12-25T19:58:49+00:00
- commit: 41b17c5
- uncommitted changes: yes
- machine: Apple M6, 12 CPUs, Darwin arm64
- Python: 3.13.18
- provider: normal
- provider seconds: scoring 1.3-4.1, planning 3.9-4.6, report 2.2-2.6 (slow: x2.5; rate-limited: 30% get a 429)
- scoring mode: direct
- client: connections opened before each run
- tracing: off
- uvicorn workers: 1
- thread limit: 40
- DB pool: 5 + 10 overflow, 30 s wait
- open file limit: 1048575
- seed: 1
- levels: [0, 80]
- runs per level: 1
- warm-up / window / class spread, s: 3 / 12 / 2
- saves / histories per second: 5 / 2

**Inconclusive: whether answer saving stalls is not known.** No stall at levels []; levels [80] could not be judged (a stall is a median run p95 of successful saves over 300 ms).

Inconclusive levels, with a failed save or no valid run: [80].

Over twice idle (not a stall by itself): no level judged. Idle save p95, median of runs (min-max): 18 (18-18) ms.

Only the levels tested were measured, so the real threshold could lie between two of them.

## Latency

Milliseconds from the scheduled send time, pooled over valid runs, failed requests included. With few samples p99 is close to the maximum.

| level | endpoint | samples | p50 | p95 | p99 | run p95 median (min-max) | errors |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | save | 60 | 16 | 18 | 19 | 18 (18-18) | none |
| 0 | history | 24 | 14 | 17 | 17 | 17 (17-17) | none |

## Reports and peaks

Peaks are the highest of any valid run. Reports per second counts completed reports over the time from the first finish to the last report outcome, failures included.

| level | valid runs | reports | failed reports | reports/s median (min-max) | finish to report p50 / p95 / max ms | threads in use | threads waiting | DB connections | provider calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 1/1 | 0 | 0 | 0 (0-0) | - | 2 | 0 | 2 | 0 |
| 80 | 0/1 | 0 | 0 | - | - | - | - | - | - |

**Invalid runs, left out:** level 80 (the client sent late (p99 339 ms)).

The latest any request had been sent: 353 ms after its scheduled time.

## Not measured

- Real sign-in is replaced. It makes a network call to Firebase that holds a thread.
- The client, the API and Postgres share one machine, so they compete for CPU and the network costs nothing.
- Gemini is simulated: its own limits and latency under load are not measured.
- One API process with one worker, direct scoring mode.
