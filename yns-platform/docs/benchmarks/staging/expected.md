# Item 13b: what we expect from the scaling tests

Written on 25 December 2026, before any of these tests ran. Don't edit a prediction after its test: write what happened in the results instead.

**Gemini is simulated.** A score takes 1.3 to 4.1 seconds and a report 2.2 to 2.6, as measured with the real one on 24 December.
The numbers come from a small simulation of a first-in, first-out queue, with 0.15 seconds added to each task for the database and the network.

**The load.** 90 students finish within 10 seconds, each with 6 unscored answers, so every finish makes 7 tasks (6 scores and a report). In real use most
answers are scored during the interview, and 1 is left. That load is over in seconds and could not fill 4 workers.

## Session A: tests 1 and 4

**Test 1: 1, 2 and 4 workers.** Each worker takes 10 tasks at once, and the queue's limits go up to match. The workers are kept warm, so this measures capacity and not start-up.

| Workers | Tasks a minute while the queue has work | Half the reports written within | Last report after about |
|---|---|---|---|
| 1 | 214 | 163 s | 179 s |
| 2 | 430 | 79 s | 91 s |
| 4 | 870 | 38 s | 46 s |

- Throughput doubles each time, within 10%. The limit is the 10 tasks each worker takes, not the CPU or the database. If 4 workers fall short, suspect the dispatch rate of Cloud Tasks first, then the worker's CPU.
- Most reports arrive close together near the end, because a report joins the queue behind everyone's answers.

**Test 4: database connections.** The small database has 22 usable connections, the larger one about 397. "Budget" is what the API and the workers may open together.

| Database | Pool per instance | Workers | Budget | Expected |
|---|---|---|---|---|
| Small | 6 | 2 | 18 | Works. The safe limit |
| Small | 6 | 4 | 30 | Over 22. Some connections are refused: failed tasks that are retried, and some failed saves |
| Small | 15 | 1 | 30 | Over 22 on paper, but works: 10 tasks at once hold about 7 connections |
| Small | 15 | 2 | 45 | Close to the limit, with some refusals |
| Larger | 6 | 4 | 40 | Works, at the same speed as test 1 with 4 workers. A small pool costs little, because tasks hold no connection while Gemini works |

## Session B: tests 2 and 5

**Test 2: requests per API instance, at 20, 40 and 80.** 20 new interviews a second for 4 minutes, up to 10 instances. Each one holds a thread for about 4.3 seconds, and an instance makes at most 20 AI calls at once.

| Limit | Instances | New interviews refused with a 503 |
|---|---|---|
| 80 (today) | Stays at 1. About 36 requests at once is under the 48 (60% of 80) that adds an instance | About 75% |
| 40 | 2 or 3 | About half |
| 20 | 6 to 8 | Almost none after the first minute |

So 20 is the only one that adds instances before the threads or the AI limit run out.

**Test 5: overload.** 1 worker and at most 2 API instances, with twice the finishes and new interviews they can handle. About half of the new interviews are refused, in under 1.5 seconds.
Saving stays under 300 ms (p95). Reports come late, and none are lost.

**Added after session A, before test 5 ran.** Each run is 3 minutes of 1 finish a second (420 tasks a minute, against the 214 that 1 worker did in test 1) and 20 new interviews a second (against about 9).
The prediction above is for a limit of 40 requests per instance. We also run it at 20, because the two limits can work against each other: an instance makes 20 AI calls at once, so at a limit of 20 it is full before the app can refuse anything.

| Limit | New interviews refused by | Saving, p95 | Failed saves |
|---|---|---|---|
| 40 | The app, in under 1.5 s | Under 300 ms | None |
| 20 | Cloud Run, after a wait of several seconds | Several seconds | Some |

If that is right, 40 is the better setting even if 20 adds instances sooner in test 2.
Half the reports are read within about 3 minutes, and the last one about 6 minutes after the first finish.

## Session C: tests 3, 6 and 7, and one check of the model

**Test 3: burst or steady.** Workers start from zero, up to 4. In the burst, the first new worker takes 5 to 10 seconds, and the last report comes 10 to 15 seconds later than with warm workers (46 s).
With a steady 0.5 finishes a second for 15 minutes, 2 workers are enough, and a report is written within 10 seconds (p95).

**Test 6: one queue or two.** 50 students, 1 worker, the same total limits.

| | Half the reports within | 95% within | Last report after |
|---|---|---|---|
| Shared | 90 s | 93 s | 99 s |
| Separate, half each | 91 s | 162 s | 172 s |

Separate queues help the first students and hurt the last, because half of the capacity sits idle. Expect to keep one queue.

**Test 7: cold start.** From zero, the first report takes 10 to 20 seconds longer, because the API and then the worker have to start. A warm instance of each removes that, for about $20 a month.

**Checking the model.** For the usual load (1 unscored answer), half of 100 students' reports are written within 37 s with 1 worker, 17 s with 2 and 7 s with 4. The check runs 90 students with 2 workers.

## A limit we found while preparing

The sweep queues work again after 2 minutes, and marks it failed after about 8. It can't tell lost work from work that is still waiting in a long queue. So **no answer may wait 8 minutes**, or it fails while its task is
still in the queue. By the simulation, 1 worker gets there with about 1,700 students finishing together, or about 280 if none of their answers were scored yet. The sweep is paused during these tests.
