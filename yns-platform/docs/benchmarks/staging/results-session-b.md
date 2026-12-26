# Item 13b, session B: results of tests 2 and 5

26 December 2026, on staging, with the larger database (2 vCPU, 7.5 GB). **Gemini was simulated.** Three runs of each setup, all valid.
The predictions are in [expected.md](expected.md). Each run has a client file (`NAME.md`) and a server file (`NAME.server.md`).

An "interview start" is the request that plans a new interview. It makes an AI call of about 4.3 s inside the API. Each API instance makes at most 20 AI calls at once, and refuses a start that waits over 1 s for a place.

## Test 2: only a limit of 20 made the API grow
20 interview starts a second for 4 minutes, up to 10 API instances, 4,800 starts a run.

| Requests at once per instance | Starts refused, by run | Predicted | Instances doing the work | Predicted |
|---|---|---|---|---|
| 80 (today) | 52, 42, 52% | 75% | 2 | 1 |
| 40 | 53, 53, 46% | about half | 2, 2, 3 | 2 or 3 |
| 20 | **0, 0, 0%** | almost none | 6 to 9 | 6 to 8 |

- **Refusing quickly hides the demand.** A refused start leaves after about 1 s, so the instances never look full enough for Cloud Run to add more. At 40, each held about 31 requests on average, 77% of its limit, for 4 minutes, and in two of three runs none was added. Google's guide says 60%.
- Saving an answer stayed quick at every limit: p95 134 to 381 ms.
- **The runs did not start from one instance,** as planned. A new version starts with about as many instances as the old one had. This doesn't explain the result: the first run at 20 began with 3 and grew to 9, and a run at 80 that began with 6 shrank to 2 and then refused starts.

## Test 5: only a limit above 20 kept students' work safe
1 worker and 2 API instances at most, 3 minutes of 1 finish and 20 starts a second, about twice what they can handle. Totals of three runs.

| | Limit 40 | Limit 20 |
|---|---|---|
| Answer saves that failed | **0 of 2,700** | 1,793 of 2,700 |
| Saving, p95 by run | 0.35, 1.9, 5.7 s | about 55 s for those that worked |
| Finishes that failed | 0 of 540 | 360 of 540 |
| Reports the student got | 540 of 540, the last after 4 min 23 s | 126 of 540 |
| Starts refused, and how | About half, by the app, median 1.1 to 1.2 s | About 63%, by Cloud Run, some after 55 s |

- **At 20, an instance is full of AI calls before the app can refuse any.** Everyone then waits in Cloud Run's line, and savers are turned away with the rest.
- **Nothing that was accepted was lost.** Every accepted finish got its report written, also at 20, where some students' requests to read it were refused.
- The worker did 206 to 209 tasks a minute, against 214 in test 1.
- **Slow saves at 40, in the last two runs: not proven.** The app itself answered within 0.23 s (p95), so the time went before the request reached it. Both instances were at 40 at their fullest, so requests may have waited for room, but the first run was just as full. The network between the Mac and Google is the other candidate.

## Where the predictions were wrong
- Test 5 at 40: saving under 300 ms (p95). It was 0.35 to 5.7 s.
- Test 5 at 20: a wait of several seconds. It was almost a minute.
- Test 2 at 80: 1 instance and 75% refused. It started with at least 2 and kept 2.

## Settings that follow
- **Use 20, and allow 10 API instances.** By calculation that is about 46 starts a second (10 × 20 places ÷ 4.35 s), far more than a class of 300 makes. Only 20 a second was tested.
- **Never use 20 with few instances.** With 2, it fails above about 9 starts a second, and takes saving down with it.
- Connections: 10 API instances and 4 workers with pools of 6 need at most 84, so this needs a larger database than `db-f1-micro`.
- Rejected: 40. It protects saving better, but refused half of the starts at 20 a second while 7 more instances were allowed.
- Not tested: a limit between the two with fewer AI calls per instance, or a shorter wait before refusing.
