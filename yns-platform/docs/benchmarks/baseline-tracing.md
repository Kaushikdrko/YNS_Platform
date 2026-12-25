# API load test: baseline-tracing

- date: 2026-12-25T18:56:33+00:00
- commit: 00a31ec
- uncommitted changes: yes
- machine: Apple M6, 12 CPUs, Darwin arm64
- Python: 3.13.18
- provider: normal
- provider seconds: scoring 1.3-4.1, planning 3.9-4.6, report 2.2-2.6 (slow: x2.5; rate-limited: 30% get a 429)
- scoring mode: direct
- tracing: file
- uvicorn workers: 1
- thread limit: 40
- DB pool: 5 + 10 overflow, 30 s wait
- open file limit: 1048575
- seed: 1
- levels: [0, 10, 20, 30, 40, 60, 80]
- runs per level: 3
- warm-up / window / class spread, s: 3 / 12 / 2
- saves / histories per second: 5 / 2
- trace file: .local-logs/baseline-tracing.trace.jsonl, 15120711 bytes

Answer saving first stalls at **40 students finishing together** (a stall is a median run p95 of successful saves over 300 ms).

Inconclusive levels, with a failed save or no valid run: [80].

Over twice idle (not a stall by itself): level 40 first. Idle save p95, median of runs (min-max): 19 (19-19) ms.

Only the levels tested were measured, so the real threshold could lie between two of them.

## Latency

Milliseconds from the scheduled send time, pooled over valid runs, failed requests included. With few samples p99 is close to the maximum.

| level | endpoint | samples | p50 | p95 | p99 | run p95 median (min-max) | errors |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | save | 180 | 16 | 19 | 23 | 19 (19-19) | none |
| 0 | history | 72 | 16 | 19 | 24 | 19 (17-19) | none |
| 10 | save | 180 | 16 | 21 | 24 | 21 (20-21) | none |
| 10 | history | 72 | 15 | 21 | 22 | 21 (19-22) | none |
| 10 | finish | 30 | 11 | 16 | 18 | 16 (13-18) | none |
| 10 | report | 30 | 5194 | 6211 | 6664 | 6211 (6191-6664) | none |
| 20 | save | 180 | 16 | 21 | 30 | 20 (19-23) | none |
| 20 | history | 72 | 16 | 21 | 60 | 20 (18-22) | none |
| 20 | finish | 60 | 11 | 15 | 21 | 14 (13-19) | none |
| 20 | report | 60 | 5011 | 6315 | 6487 | 6225 (6212-6322) | none |
| 30 | save | 180 | 17 | 22 | 25 | 21 (21-22) | none |
| 30 | history | 72 | 16 | 21 | 81 | 21 (20-22) | none |
| 30 | finish | 90 | 10 | 14 | 22 | 14 (14-16) | none |
| 30 | report | 90 | 5176 | 6372 | 6614 | 6235 (6149-6543) | none |
| 40 | save | 180 | 19 | 1816 | 2894 | 1417 (1353-2495) | none |
| 40 | history | 72 | 17 | 2016 | 3092 | 1517 (1453-2595) | none |
| 40 | finish | 120 | 10 | 15 | 18 | 15 (12-16) | none |
| 40 | report | 120 | 5087 | 6220 | 6476 | 6187 (6121-6412) | none |
| 60 | save | 180 | 21 | 2196 | 2807 | 2189 (2001-2417) | none |
| 60 | history | 72 | 23 | 2486 | 3098 | 2194 (2011-2616) | none |
| 60 | finish | 180 | 10 | 2948 | 3096 | 2776 (2467-3022) | none |
| 60 | report | 180 | 5740 | 7308 | 7824 | 7308 (7039-7332) | none |

## Reports and peaks

Peaks are the highest of any valid run. Reports per second counts completed reports over the time from the first finish to the last report outcome, failures included.

| level | valid runs | reports | failed reports | reports/s median (min-max) | finish to report p50 / p95 / max ms | threads in use | threads waiting | DB connections | provider calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 3/3 | 0 | 0 | 0 (0-0) | - | 2 | 0 | 2 | 0 |
| 10 | 3/3 | 30 | 0 | 1.31 (1.3-1.36) | 5204 / 6222 / 6680 | 12 | 0 | 2 | 10 |
| 20 | 3/3 | 60 | 0 | 2.52 (2.39-2.61) | 5021 / 6328 / 6497 | 22 | 0 | 3 | 20 |
| 30 | 3/3 | 90 | 0 | 3.86 (3.54-3.94) | 5187 / 6379 / 6626 | 32 | 0 | 4 | 30 |
| 40 | 3/3 | 120 | 0 | 4.85 (4.79-4.97) | 5095 / 6228 / 6551 | 40 | 22 | 4 | 40 |
| 60 | 3/3 | 180 | 0 | 5.01 (4.84-5.1) | 6014 / 9847 / 10840 | 40 | 41 | 5 | 40 |
| 80 | 0/3 | 0 | 0 | - | - | - | - | - | - |

**Invalid runs, left out:** level 80 (the client sent late (p99 144 ms)), level 80 (the client sent late (p99 191 ms)), level 80 (the client sent late (p99 155 ms)).

The latest any request had been sent: 192 ms after its scheduled time.

## Not measured

- Real sign-in is replaced. It makes a network call to Firebase that holds a thread.
- The client, the API and Postgres share one machine, so they compete for CPU and the network costs nothing.
- Gemini is simulated: its own limits and latency under load are not measured.
- One API process with one worker, direct scoring mode.
