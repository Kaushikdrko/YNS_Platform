# API load test: baseline

- date: 2026-12-25T18:45:45+00:00
- commit: 00a31ec
- uncommitted changes: yes
- machine: Apple M6, 12 CPUs, Darwin arm64
- Python: 3.13.18
- provider: normal
- provider seconds: scoring 1.3-4.1, planning 3.9-4.6, report 2.2-2.6 (slow: x2.5; rate-limited: 30% get a 429)
- scoring mode: direct
- tracing: off
- uvicorn workers: 1
- thread limit: 40
- DB pool: 5 + 10 overflow, 30 s wait
- open file limit: 1048575
- seed: 1
- levels: [0, 10, 20, 30, 40, 60, 80]
- runs per level: 3
- warm-up / window / class spread, s: 3 / 12 / 2
- saves / histories per second: 5 / 2

Answer saving first stalls at **40 students finishing together** (a stall is a median run p95 of successful saves over 300 ms).

Inconclusive levels, with a failed save or no valid run: [80].

Over twice idle (not a stall by itself): level 40 first. Idle save p95, median of runs (min-max): 19 (18-19) ms.

Only the levels tested were measured, so the real threshold could lie between two of them.

## Latency

Milliseconds from the scheduled send time, pooled over valid runs, failed requests included. With few samples p99 is close to the maximum.

| level | endpoint | samples | p50 | p95 | p99 | run p95 median (min-max) | errors |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | save | 180 | 15 | 19 | 20 | 19 (18-19) | none |
| 0 | history | 72 | 15 | 18 | 20 | 17 (17-19) | none |
| 10 | save | 180 | 15 | 19 | 21 | 19 (18-19) | none |
| 10 | history | 72 | 15 | 18 | 20 | 17 (17-19) | none |
| 10 | finish | 30 | 11 | 14 | 15 | 14 (12-15) | none |
| 10 | report | 30 | 5195 | 6205 | 6657 | 6205 (6200-6657) | none |
| 20 | save | 180 | 15 | 19 | 20 | 19 (18-19) | none |
| 20 | history | 72 | 14 | 18 | 21 | 17 (17-18) | none |
| 20 | finish | 60 | 9 | 13 | 19 | 13 (13-14) | none |
| 20 | report | 60 | 5002 | 6317 | 6481 | 6226 (6206-6331) | none |
| 30 | save | 180 | 15 | 19 | 21 | 19 (19-20) | none |
| 30 | history | 72 | 15 | 18 | 21 | 18 (18-19) | none |
| 30 | finish | 90 | 10 | 14 | 18 | 14 (13-15) | none |
| 30 | report | 90 | 5163 | 6371 | 6619 | 6240 (6149-6551) | none |
| 40 | save | 180 | 17 | 1795 | 2820 | 1397 (1252-2421) | none |
| 40 | history | 72 | 17 | 1993 | 3020 | 1497 (1351-2521) | none |
| 40 | finish | 120 | 9 | 12 | 15 | 12 (11-13) | none |
| 40 | report | 120 | 5094 | 6239 | 6480 | 6288 (6118-6401) | none |
| 60 | save | 180 | 20 | 2221 | 2809 | 2221 (1978-2420) | none |
| 60 | history | 72 | 20 | 2457 | 3103 | 2222 (2000-2620) | none |
| 60 | finish | 180 | 10 | 2951 | 3100 | 2803 (2437-3027) | none |
| 60 | report | 180 | 5758 | 7288 | 7817 | 7268 (7015-7335) | none |

## Reports and peaks

Peaks are the highest of any valid run. Reports per second counts completed reports over the time from the first finish to the last report outcome, failures included.

| level | valid runs | reports | failed reports | reports/s median (min-max) | finish to report p50 / p95 / max ms | threads in use | threads waiting | DB connections | provider calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 3/3 | 0 | 0 | 0 (0-0) | - | 2 | 0 | 2 | 0 |
| 10 | 3/3 | 30 | 0 | 1.31 (1.3-1.36) | 5209 / 6216 / 6665 | 12 | 0 | 3 | 10 |
| 20 | 3/3 | 60 | 0 | 2.52 (2.39-2.61) | 5013 / 6324 / 6489 | 22 | 0 | 3 | 20 |
| 30 | 3/3 | 90 | 0 | 3.86 (3.54-3.94) | 5174 / 6379 / 6627 | 32 | 0 | 3 | 30 |
| 40 | 3/3 | 120 | 0 | 4.85 (4.79-4.98) | 5104 / 6248 / 6539 | 40 | 22 | 4 | 40 |
| 60 | 3/3 | 180 | 0 | 5 (4.84-5.09) | 6026 / 9817 / 10625 | 40 | 41 | 5 | 40 |
| 80 | 0/3 | 0 | 0 | - | - | - | - | - | - |

**Invalid runs, left out:** level 80 (the client sent late (p99 175 ms)), level 80 (the client sent late (p99 191 ms)), level 80 (the client sent late (p99 187 ms)).

The latest any request had been sent: 197 ms after its scheduled time.

## Not measured

- Real sign-in is replaced. It makes a network call to Firebase that holds a thread.
- The client, the API and Postgres share one machine, so they compete for CPU and the network costs nothing.
- Gemini is simulated: its own limits and latency under load are not measured.
- One API process with one worker, direct scoring mode.
