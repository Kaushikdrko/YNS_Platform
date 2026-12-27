# Server side: drill-dead-worker

Milliseconds are p50 / p95 / max.

- Reports written: 11 of 25 finishes, 0.8 a minute. Those that the sweep queued again are not in this count
- Tasks: 29, 2.4 a minute from the first start to the last
- An answer waited for its score: 275056 / 339070 / 339070
- A report waited after the last score: 413473 / 482817 / 482817
- Finish to report written: 736521 / 744695 / 744695
- Refused or failed: 76 x yns-worker 503
- Logged by the app: 50 x lease_replaced, 50 x worker_exit_after_claim

## yns-api

- Instances that got requests: 1, first at second 2.7
- Most requests at once: 1 in all, 1 in one instance
- Wait for a thread: 1 / 1 / 2. Most threads in use: 0.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /api/sessions/{session_id}/finish | 25 | 25 x 200 | 227 / 255 / 316 |

## yns-worker

- Instances that got requests: 28, first at second 17.7, 21.7, 33.8, 51.9, 93.5, 106.1, 157.2, 172.2, 226.6, 237.7, 272.3, 308.1, 343.9, 348.4, 379.3, 391.8, 398.1, 425.6, 463.5, 467.5, 470.0, 473.7, 489.8, 501.8, 540.7, 551.1, 566.1, 671.6
- Most requests at once: 3 in all, 1 in one instance
- Wait for a thread: 0 / 1 / 2. Most threads in use: 0.0
- Time in Gemini: 2446 / 3948 / 4038. Most calls at once: 3. Calls: 25 x evaluate_answer ok, 25 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 47 | 43 x 200, 4 x 503 | 1722 / 4725 / 4971 |
| POST /tasks/sweep | 6 | 6 x 200 | 1070 / 1811 / 1811 |
| POST /tasks/write-report | 78 | 56 x 200, 22 x 503 | 43 / 2752 / 3279 |

Database processor, one point a minute: 8%, 8%, 7%, 8%, 8%, 7%, 7%, 8%, 8%, 8%, 7%, 7%, 7%, 8%, 7%

## Instances started

- yns-worker at second 3.6, AUTOSCALING, ready after 5.4 s
- yns-worker at second 6.7, AUTOSCALING, ready after 3.9 s
- yns-worker at second 10.6, AUTOSCALING, ready after 4.7 s
- yns-worker at second 13.7, AUTOSCALING, ready after 4.1 s
- yns-worker at second 26.7, AUTOSCALING, ready after 3.9 s
- yns-worker at second 42.6, AUTOSCALING, ready after 4.6 s
- yns-worker at second 62.6, AUTOSCALING, ready after 4.9 s
- yns-worker at second 73.7, AUTOSCALING, ready after 3.8 s
- yns-worker at second 83.6, AUTOSCALING, ready after 6.1 s
- yns-worker at second 104.4, AUTOSCALING, ready after 5.8 s
- yns-worker at second 122.4, AUTOSCALING, ready after 4.7 s
- yns-worker at second 143.4, AUTOSCALING, ready after 5.4 s
- yns-worker at second 147.6, AUTOSCALING, ready after 4.8 s
- yns-worker at second 167.7, AUTOSCALING, ready after 8.9 s
- yns-worker at second 185.6, AUTOSCALING, ready after 5.6 s
- yns-worker at second 196.6, AUTOSCALING, ready after 4.7 s
- yns-worker at second 206.6, AUTOSCALING, ready after 4.8 s
- yns-worker at second 217.4, AUTOSCALING, ready after 5.6 s
- yns-worker at second 242.6, AUTOSCALING, ready after 4.7 s
- yns-worker at second 252.4, AUTOSCALING, ready after 5.1 s
- yns-worker at second 262.7, AUTOSCALING, ready after 8.7 s
- yns-worker at second 282.6, AUTOSCALING, ready after 4.9 s
- yns-worker at second 287.7, AUTOSCALING, ready after 4.1 s
- yns-worker at second 298.7, AUTOSCALING, ready after 4.1 s
- yns-worker at second 318.6, AUTOSCALING, ready after 4.9 s
- yns-worker at second 324.4, AUTOSCALING, ready after 4.7 s
- yns-worker at second 334.7, AUTOSCALING, ready after 4.1 s
- yns-worker at second 359.4, AUTOSCALING, ready after 4.6 s
- yns-worker at second 384.7, AUTOSCALING, ready after 8.4 s
- yns-worker at second 387.6, AUTOSCALING, ready after 5.2 s
- yns-worker at second 411.7, AUTOSCALING, ready after 4.0 s
- yns-worker at second 456.4, AUTOSCALING, ready after 4.8 s
- yns-worker at second 462.6, AUTOSCALING, ready after 4.7 s
- yns-worker at second 464.5, AUTOSCALING, ready after 5.5 s
- yns-worker at second 466.4, AUTOSCALING, ready after 4.6 s
- yns-worker at second 476.7, AUTOSCALING, ready after 9.6 s
- yns-worker at second 480.4, AUTOSCALING, ready after 4.7 s
- yns-worker at second 482.6, AUTOSCALING, ready after 4.7 s
- yns-worker at second 486.4, AUTOSCALING, ready after 4.6 s
- yns-worker at second 494.7, AUTOSCALING, ready after 4.6 s
- yns-worker at second 510.4, AUTOSCALING, ready after 5.2 s
- yns-worker at second 520.6, AUTOSCALING, ready after 4.7 s
- yns-worker at second 530.7, AUTOSCALING, ready after 4.1 s
- yns-worker at second 599.6, AUTOSCALING, ready after 4.9 s
- yns-worker at second 609.6, AUTOSCALING, ready after 4.5 s
- yns-worker at second 620.6, AUTOSCALING, ready after 4.7 s
- yns-worker at second 630.6, AUTOSCALING, ready after 4.5 s
- yns-worker at second 640.6, AUTOSCALING, ready after 4.8 s
- yns-worker at second 651.6, AUTOSCALING, ready after 4.6 s
- yns-worker at second 661.6, AUTOSCALING, ready after 4.8 s
