# API load test: baseline-repeat

- date: 2026-12-25T18:51:13+00:00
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

Over twice idle (not a stall by itself): level 40 first. Idle save p95, median of runs (min-max): 18 (17-19) ms.

Only the levels tested were measured, so the real threshold could lie between two of them.

## Latency

Milliseconds from the scheduled send time, pooled over valid runs, failed requests included. With few samples p99 is close to the maximum.

| level | endpoint | samples | p50 | p95 | p99 | run p95 median (min-max) | errors |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | save | 180 | 15 | 18 | 21 | 18 (17-19) | none |
| 0 | history | 72 | 14 | 18 | 20 | 17 (15-19) | none |
| 10 | save | 180 | 15 | 19 | 20 | 19 (17-19) | none |
| 10 | history | 72 | 14 | 17 | 18 | 17 (16-18) | none |
| 10 | finish | 30 | 11 | 27 | 29 | 13 (12-29) | none |
| 10 | report | 30 | 5206 | 6201 | 6664 | 6201 (6197-6664) | none |
| 20 | save | 180 | 15 | 18 | 21 | 19 (17-19) | none |
| 20 | history | 72 | 15 | 18 | 19 | 18 (15-18) | none |
| 20 | finish | 60 | 10 | 15 | 16 | 14 (14-15) | none |
| 20 | report | 60 | 5007 | 6324 | 6479 | 6228 (6205-6337) | none |
| 30 | save | 180 | 15 | 19 | 20 | 19 (18-19) | none |
| 30 | history | 72 | 15 | 19 | 20 | 19 (17-19) | none |
| 30 | finish | 90 | 10 | 13 | 21 | 12 (12-13) | none |
| 30 | report | 90 | 5172 | 6371 | 6617 | 6239 (6148-6547) | none |
| 40 | save | 180 | 17 | 1795 | 2873 | 1397 (1347-2475) | none |
| 40 | history | 72 | 16 | 1993 | 3071 | 1496 (1447-2574) | none |
| 40 | finish | 120 | 9 | 13 | 21 | 12 (12-14) | none |
| 40 | report | 120 | 5079 | 6217 | 6474 | 6177 (6114-6413) | none |
| 60 | save | 180 | 20 | 2181 | 2791 | 2181 (1966-2402) | none |
| 60 | history | 72 | 20 | 2449 | 3083 | 2181 (2006-2601) | none |
| 60 | finish | 180 | 10 | 2935 | 3081 | 2764 (2428-3008) | none |
| 60 | report | 180 | 5742 | 7311 | 7832 | 7310 (7049-7351) | none |

## Reports and peaks

Peaks are the highest of any valid run. Reports per second counts completed reports over the time from the first finish to the last report outcome, failures included.

| level | valid runs | reports | failed reports | reports/s median (min-max) | finish to report p50 / p95 / max ms | threads in use | threads waiting | DB connections | provider calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 3/3 | 0 | 0 | 0 (0-0) | - | 2 | 0 | 2 | 0 |
| 10 | 3/3 | 30 | 0 | 1.31 (1.3-1.36) | 5219 / 6212 / 6675 | 12 | 0 | 2 | 10 |
| 20 | 3/3 | 60 | 0 | 2.52 (2.39-2.61) | 5019 / 6332 / 6486 | 22 | 0 | 3 | 20 |
| 30 | 3/3 | 90 | 0 | 3.86 (3.54-3.94) | 5181 / 6381 / 6626 | 32 | 0 | 3 | 30 |
| 40 | 3/3 | 120 | 0 | 4.85 (4.79-4.98) | 5084 / 6226 / 6539 | 40 | 22 | 4 | 40 |
| 60 | 3/3 | 180 | 0 | 5 (4.84-5.1) | 6033 / 9866 / 10782 | 40 | 41 | 5 | 40 |
| 80 | 0/3 | 0 | 0 | - | - | - | - | - | - |

**Invalid runs, left out:** level 80 (the client sent late (p99 153 ms)), level 80 (the client sent late (p99 215 ms)), level 80 (the client sent late (p99 193 ms)).

The latest any request had been sent: 218 ms after its scheduled time.

## Not measured

- Real sign-in is replaced. It makes a network call to Firebase that holds a thread.
- The client, the API and Postgres share one machine, so they compete for CPU and the network costs nothing.
- Gemini is simulated: its own limits and latency under load are not measured.
- One API process with one worker, direct scoring mode.
