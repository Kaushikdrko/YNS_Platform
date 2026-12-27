# Item 13c: results of the recovery drill

26 and 27 December 2026, on staging, with the small database (`db-f1-micro`). **Gemini was simulated.** The predictions are in [expected.md](expected.md). Each part has a client file (`drill-NAME.md`) and a server file (`drill-NAME.server.md`).

**A shorter drill than planned.** The plan asked for each failure 20 times. Workers died 50 times and 40 tasks were lost, each in one run. **The database was restarted 5 times, not 20.**

## The result
**Nothing was lost, and nobody repaired anything.** No answer, score, report or confirmed save was missing in any part.
Recovery after dead workers was about 3 times slower than predicted in this run.

| Failure | What was hit | Recovered | Half back within | 95% within | Predicted |
|---|---|---|---|---|---|
| Worker dies holding an answer | 25 answers | 25 | 195 s | 235 s | 75 and 90 s |
| Worker dies holding a report | 25 reports | 25 | 261 s | 398 s | 155 and 175 s |
| Lost answers | 20 answers | 20 | 220 s | 228 s | 3 to 4 and 4 to 5 minutes |
| Lost reports | 20 reports | 20 | 208 s | 332 s | 3 to 4 and 5 to 6 minutes |
| Database restarts, 5 times | 53 waiting reports | 53 | 0 to 148 s | 32 to 157 s | 90 and 180 s |

Times count from the worker's death, from the emptied queue, and from the database's first reply. For the restarts they are the lowest and highest of the five.

## Dead workers
- Each of 50 tasks killed the worker that took it. Another worker did the work once the claim ran out. No Gemini call was repeated, because the worker dies before the call.
- **All 25 reports came later than the 5 minutes that the page waits** (12 minutes after the finish at the median, 4 predicted). They were saved, so those students would find them in their history.
- **Most of the wait was in the queue.** For about 5 minutes it started one task every 10 to 45 s, although four could run at once and a new worker was ready in 4 to 9 s. Google
  [says](https://docs.cloud.google.com/tasks/docs/common-pitfalls) that many 503s slow down a whole queue, and there were 76. That fits, but we did not prove it.
- 50 deaths in a row is far harsher than real use. We did not measure a single death.

## Database restarts
- The database was away for 7 to 8 s each time (1 to 2 minutes guessed).
- Five students were saving at that moment. Each had a save fail, and it worked about 10 s later. All 2,035 confirmed saves were still there.
- All 100 reports were written within 186 s of the finish, inside the 5 minutes.
- In two of the five restarts, half of the waiting reports took 132 and 148 s, longer than the 90 s predicted.
- Gemini was called 725 times for 700 pieces of work, so 25 calls were repeated.

## Lost tasks
- All 40 tasks were deleted from the paused queue. The sweep queued each piece of work again, once, and it was done about as fast as predicted.
- The recovery time includes 75 s in which the drill itself waited, and up to 2 minutes until the next sweep.
- **10 of the 40 reports came later than the 5 minutes that the page waits,** as predicted. The sweep takes 10 reports at a time, so the last 10 needed a second one, 2 minutes later.
- No Gemini call was repeated: 20 scores and 40 reports for 20 answers and 40 interviews.

**The script marked this run as invalid, and we count it anyway.** 75 s after the queue was emptied, Google's list still showed 40 tasks. The worker's traces show that none of them ran:
- A task carries the trace of the request that queued it. None of the 60 requests to the worker belonged to a student's finish.
- The worker got no request until the first sweep, about 330 s into the run. If the old tasks had survived, it would have got about 40 more than the 60 that the sweep explains.

So the list was probably out of date. The result files are unchanged and still say `INVALID RUN`.

**The first run, on 26 December, does not count** (`invalid/`). Google went on sending tasks for at least 15 s after the queue was paused, so 32 of the 40 reports were written normally. The other 8 were lost, and the sweep brought all 8 back.
The drill now waits 2 minutes after pausing.

## Not covered
- A worker that dies during or after its Gemini call (tested locally), a restart of the larger database, and the 15 other restarts in the plan.
