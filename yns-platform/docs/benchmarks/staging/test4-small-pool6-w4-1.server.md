# Server side: test4-small-pool6-w4-1

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 24.5 a minute
- Tasks: 630, 173.9 a minute from the first start to the last
- An answer waited for its score: 22103 / 79613 / 141468
- A report waited after the last score: 37738 / 73933 / 208831
- Finish to report written: 72453 / 144865 / 219694
- Refused or failed: 129 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.0
- Most requests at once: 80 in all, 80 in one instance
- Wait for a thread: 48 / 4200 / 6502. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 23 | 23 x 404 | 1 / 1 / 2 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 1290 / 7954 / 11101 |
| GET /api/reports/{session_id}/status | 839 | 839 x 200 | 573 / 8961 / 16495 |
| GET /api/sessions/ | 140 | 140 x 200 | 335 / 8373 / 11764 |
| GET /api/sessions/{session_id} | 833 | 833 x 200 | 587 / 8844 / 19986 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 1096 / 2604 / 3212 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 376 / 10503 / 20814 |

## yns-worker

- Instances that got requests: 4, first at second 11.0, 11.0, 12.6, 58.6
- Most requests at once: 39 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 207. Most threads in use: 9.0
- Time in Gemini: 2534 / 3940 / 4106. Most calls at once: 30. Calls: 563 x evaluate_answer ok, 95 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 650 | 540 x 200, 110 x 503 | 3162 / 6995 / 11869 |
| POST /tasks/write-report | 115 | 96 x 200, 19 x 503 | 3599 / 5207 / 6752 |

Database processor, one point a minute: 17%, 28%, 24%, 14%, 14%

## Instances started

None.
