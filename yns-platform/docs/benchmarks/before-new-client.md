# API load test: before-new-client

- date: 2026-12-25T20:52:11+00:00
- commit: 00a31ec
- uncommitted changes: yes
- machine: Apple M6, 12 CPUs, Darwin arm64
- Python: 3.13.18
- provider: normal
- provider seconds: scoring 1.3-4.1, planning 3.9-4.6, report 2.2-2.6 (slow: x2.5; rate-limited: 30% get a 429)
- scoring mode: direct
- client: one for each student, connected before each run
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

Over twice idle (not a stall by itself): level 40 first. Idle save p95, median of runs (min-max): 19 (18-21) ms.

Only the levels tested were measured, so the real threshold could lie between two of them.

## Latency

Milliseconds from the scheduled send time, pooled over valid runs, failed requests included. With few samples p99 is close to the maximum.

| level | endpoint | samples | p50 | p95 | p99 | run p95 median (min-max) | errors |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | save | 180 | 16 | 20 | 22 | 19 (18-21) | none |
| 0 | history | 72 | 15 | 20 | 21 | 18 (17-20) | none |
| 10 | save | 180 | 17 | 20 | 22 | 20 (18-20) | none |
| 10 | history | 72 | 16 | 20 | 21 | 19 (19-20) | none |
| 10 | finish | 30 | 10 | 16 | 17 | 16 (11-17) | none |
| 10 | report | 30 | 5197 | 6206 | 6671 | 6206 (6199-6671) | none |
| 20 | save | 180 | 16 | 21 | 24 | 21 (17-22) | none |
| 20 | history | 72 | 16 | 20 | 24 | 19 (17-22) | none |
| 20 | finish | 60 | 10 | 14 | 20 | 14 (10-17) | none |
| 20 | report | 60 | 5010 | 6325 | 6497 | 6231 (6216-6325) | none |
| 30 | save | 180 | 16 | 21 | 25 | 21 (18-22) | none |
| 30 | history | 72 | 15 | 20 | 23 | 20 (17-21) | none |
| 30 | finish | 90 | 10 | 17 | 19 | 17 (12-18) | none |
| 30 | report | 90 | 5174 | 6377 | 6628 | 6239 (6145-6548) | none |
| 40 | save | 180 | 17 | 1805 | 2868 | 1406 (1367-2469) | none |
| 40 | history | 72 | 17 | 2005 | 3067 | 1506 (1467-2569) | none |
| 40 | finish | 120 | 9 | 16 | 18 | 15 (12-16) | none |
| 40 | report | 120 | 5082 | 6219 | 6490 | 6186 (6105-6412) | none |
| 60 | save | 180 | 19 | 2215 | 2817 | 2229 (1826-2409) | none |
| 60 | history | 72 | 18 | 2509 | 3103 | 2231 (2020-2609) | none |
| 60 | finish | 180 | 10 | 2951 | 3101 | 2819 (2488-3027) | none |
| 60 | report | 180 | 5632 | 7291 | 7797 | 7291 (7021-7309) | none |
| 80 | save | 180 | 935 | 3709 | 4504 | 3592 (3470-4108) | none |
| 80 | history | 72 | 1010 | 3609 | 4604 | 3469 (3394-4108) | none |
| 80 | finish | 240 | 17 | 3231 | 3469 | 3182 (3117-3388) | none |
| 80 | report | 240 | 6648 | 8582 | 8961 | 8409 (8256-8918) | none |

## Reports and peaks

Peaks are the highest of any valid run. Reports per second counts completed reports over the time from the first finish to the last report outcome, failures included.

| level | valid runs | reports | failed reports | reports/s median (min-max) | finish to report p50 / p95 / max ms | threads in use | threads waiting | DB connections | provider calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 3/3 | 0 | 0 | 0 (0-0) | - | 2 | 0 | 2 | 0 |
| 10 | 3/3 | 30 | 0 | 1.31 (1.3-1.36) | 5205 / 6217 / 6687 | 12 | 0 | 3 | 10 |
| 20 | 3/3 | 60 | 0 | 2.51 (2.39-2.61) | 5020 / 6333 / 6509 | 22 | 0 | 3 | 20 |
| 30 | 3/3 | 90 | 0 | 3.85 (3.54-3.94) | 5183 / 6392 / 6638 | 32 | 0 | 4 | 30 |
| 40 | 3/3 | 120 | 0 | 4.85 (4.78-4.98) | 5088 / 6227 / 6549 | 40 | 22 | 4 | 40 |
| 60 | 3/3 | 180 | 0 | 5 (4.84-5.09) | 5994 / 9842 / 10534 | 40 | 41 | 5 | 40 |
| 80 | 3/3 | 240 | 0 | 6.03 (5.89-6.13) | 8256 / 10444 / 11729 | 40 | 65 | 6 | 40 |

The latest any request had been sent: 16 ms after its scheduled time.

## Not measured

- Real sign-in is replaced. It makes a network call to Firebase that holds a thread.
- The client, the API and Postgres share one machine, so they compete for CPU and the network costs nothing.
- Gemini is simulated: its own limits and latency under load are not measured.
- One API process with one worker, direct scoring mode.
