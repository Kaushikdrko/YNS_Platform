# Server side: test4-large-pool6-w4-1

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 113.7 a minute
- Tasks: 630, 840.6 a minute from the first start to the last
- An answer waited for its score: 14371 / 28420 / 29988
- A report waited after the last score: 16556 / 28772 / 29575
- Finish to report written: 39144 / 40741 / 40926
- Refused or failed: 5 x yns-worker 503

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.2, 13.6
- Most requests at once: 36 in all, 24 in one instance
- Wait for a thread: 1 / 29 / 281. Most threads in use: 23.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 18 | 18 x 404 | 1 / 2 / 2 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 68 / 208 / 445 |
| GET /api/reports/{session_id}/status | 705 | 705 x 200 | 69 / 261 / 840 |
| GET /api/sessions/ | 140 | 140 x 200 | 70 / 148 / 619 |
| GET /api/sessions/{session_id} | 705 | 705 x 200 | 70 / 236 / 723 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 338 / 771 / 1043 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 75 / 136 / 359 |

## yns-worker

- Instances that got requests: 4, first at second 11.2, 11.3, 11.3, 11.4
- Most requests at once: 40 in all, 10 in one instance
- Wait for a thread: 0 / 2 / 65. Most threads in use: 9.0
- Time in Gemini: 2544 / 3952 / 4120. Most calls at once: 40. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2844 / 4184 / 5491 |
| POST /tasks/write-report | 100 | 95 x 200, 5 x 503 | 2493 / 2729 / 2884 |

Database processor, one point a minute: 15%, 21%, 26%

## Instances started

None.
