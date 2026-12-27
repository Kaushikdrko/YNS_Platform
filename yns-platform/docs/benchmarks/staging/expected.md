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

**Added on 26 December, before session C ran.** The predictions above stay. This says how they are tested.

- **Model check.** For 90 students, 2 workers and 1 unscored answer, the same simulation gives: half of the reports written within **15.5 s**, 95% within 17 s, the last 26.5 s after the first finish.
  It passes if the measured median is within 20% (12.4 to 18.6 s). It uses the settings that session B recommends: 20 requests per API instance, up to 10 instances (2 warm), pools of 6.
- **Test 3, burst.** Compared with `test4-large-pool6-w4`, which had the same settings but 4 warm workers: the last report was ready at 42 s in all three runs.
  Before each run there is no traffic for 16 minutes or more, until no worker holds a database connection.
- **Test 3, steady.** 0.5 finishes a second with 6 unscored answers each is 210 tasks a minute, just under what 1 worker did in test 1 (214). It starts with 1 warm worker, straight after a run of test 7.
  A second worker should start within about 2 minutes, because the first is nearly full.
- **Test 7.** One student with 6 unscored answers. The scores run side by side, so with warm instances the report is written after about 6.4 s by the simulation, and from zero after 16 to 26 s.
- **Starting from zero.** No open database connection proves that no instance that did work is left, but not that none is warm. So a run from zero only counts if the server file shows that the instance of the first request started during the run.
- **The queue is cold too.** Cloud Tasks also slows down after a long quiet time and speeds up again step by step. So the burst compares a cold queue and cold workers with warm ones. Report the time to the first task apart from the workers' start.
- **Limits of test 6.** Both setups have the same total limits, but Cloud Tasks speeds up each queue on its own and promises no order. Compare the waits of scores and reports before blaming a slow end on idle places.
- **Test 6.** Which queue goes first is mixed (shared, separate, separate, shared, shared, separate), so a change over time affects both alike.

**Added on 26 December, after the first part of session C.** In `model-w2-2` and `model-w2-3` the queue sent exactly 5 tasks a second for 25 seconds, half of its limit, while the workers had room. In test 3's steady runs it sent
1 a second for the first 30 to 35 seconds. Google [says](https://docs.cloud.google.com/tasks/docs/manage-cloud-task-scaling) that a queue which has been idle speeds up gradually, but not how. So there is one more check:

- **`model-w2-fast`** repeats the model check with a limit of 100 tasks a second and the same 20 at once. If the limit is the cause, all three medians are within 12.4 to 18.6 s. If they still vary up to 24 s, it is not.
- **The burst of test 3** will probably be slower than predicted above, because its queue has been idle too. Its prediction stays as it was.

## A limit we found while preparing

The sweep queues work again after 2 minutes, and marks it failed after about 8. It can't tell lost work from work that is still waiting in a long queue. So **no answer may wait 8 minutes**, or it fails while its task is
still in the queue. By the simulation, 1 worker gets there with about 1,700 students finishing together, or about 280 if none of their answers were scored yet. The sweep is paused during these tests.

## The recovery drill (item 13c)

Written on 26 December 2026, before it ran on staging. The numbers come from a rehearsal on a laptop with the real lease, retry and sweep times and stand-ins for Google.

**A shorter version than planned.** The plan asked for each failure 20 times. Dead workers and lost tasks hit 20 or more answers and as many reports, each kind in one run. **The database is restarted about 5 times, not 20**, with 20 students finishing around each restart.

In every case: no answer, score or report is lost, no confirmed save disappears, and nobody repairs anything.

| Failure | Clock | Half back within | 95% within | Why |
|---|---|---|---|---|
| A worker dies holding an answer | From its death | 75 s | 90 s | The claim lasts 60 s. Retries come after 10, 30 and 70 s |
| A worker dies holding a report | From its death | 155 s | 175 s | The claim lasts 120 s. The retry after 150 s gets it, or the sweep |
| Lost answers | From the emptied queue | 3 to 4 minutes | 4 to 5 minutes | We wait 75 s ourselves, then the sweep needs up to 2 minutes, and the queue starts at 1 task a second |
| Lost reports | From the emptied queue | 3 to 4 minutes | 5 to 6 minutes | The sweep takes 10 reports at a time, so 20 need two sweeps |
| The database restarts | From its first reply | 1.5 minutes | 3 minutes | Tasks that failed meanwhile wait 10 to 80 s for their next try |

- **Students' view.** After a dead worker the report comes about 4 minutes after the finish, just inside the 5 minutes that the page waits. After lost tasks, about a quarter of the reports come later than that. They are still written.
- **Saves during a restart fail** and work once the database is back. The drill tries again every 5 s. A restart takes 1 to 2 minutes (a guess).
- **Repeated Gemini calls.** None for dead workers, because they die before the call. A few for restarts, where a reply came but could not be saved.
- **What could be slower on Cloud Run:** a new instance after each death takes 5 to 13 s, and Cloud Tasks slows down when it sees many 503s.
- **Not covered:** a worker that dies during or after the Gemini call (tested locally in item 12), and a restart of the larger database.
