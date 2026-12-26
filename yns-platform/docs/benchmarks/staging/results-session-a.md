# Item 13b, session A: results of tests 1 and 4

25 December 2026, on staging. **Gemini was simulated.** 90 students finished within 10 seconds, each with 6 unscored answers, so 630 tasks a run. Three runs of each setup, all valid.
The predictions are in [expected.md](expected.md). Each run has a client file (`NAME.md`) and a server file (`NAME.server.md`).

## Test 1: twice the workers, twice the speed

Larger database (2 vCPU, 7.5 GB). Medians of three runs.

| Workers | Tasks a minute | Predicted | Half the reports read within | Predicted | Failed requests from students |
|---|---|---|---|---|---|
| 1 | 214 | 214 | 166 s | 163 s | 0 |
| 2 | 428 | 430 | 82 s | 79 s | 0 |
| 4 | 835 | 870 | 42 s | 38 s | 0 |

- **The first limit is the 10 tasks each worker takes at once.** Every worker reached 10, none waited for a thread, and the database's processor stayed at 26% or less.
- Saving stayed quick: the median was about 0.1 s in every run.
- The first run after a change of settings was slower with 1 worker (187 tasks a minute) and with 4 (584). With 4, one worker got almost no tasks for the first 30 seconds. Not explained yet: look again in test 3.

## Test 4: database connections

The small database (`db-f1-micro`) allows 25 connections, 3 of them reserved. 270 reports for each setup.

| Database | Pool per instance | Workers | Reports the student got | Failed saves | Last report, by run |
|---|---|---|---|---|---|
| Small | 6 | 2 | 270 | 0 | 135, 145, 146 s |
| Small | 6 | 4 | 270 | 1 | 226, 243, 62 s |
| Small | 15 | 1 | 258 | 0 | 290, 196, 181 s |
| Small | 15 | 2 | 218 | 184 | 259, 290, 303 s |
| Larger | 6 | 4 | 270 | 0 | 42, 42, 42 s |

- **Running out looks like this:** students get error 500 for saves and status checks, and the worker's tasks fail and are retried 10 seconds or more later. Every report was still written in the end, so nothing was lost.
- **A small pool costs nothing on the larger database.** 4 workers were as fast with 6 connections each as with 15, because a task holds no connection while Gemini works.
- **The small database is not fit for a class finishing together,** at any setting we tried. Even without errors, some saves took over 20 seconds.

### Why it was slow: not proven
The simulated AI took 2.5 s on both databases, but a scoring task took up to 4.5 s (median of a run) instead of 2.8 on the small one, and the API had all 40 threads in use. So the time went to work around the database.
Its processor averaged only 7 to 36%, one point a minute. This machine type shares a processor and is only promised a part of it, so it may have been held back at that level, but we didn't measure that.
The speed also changed from run to run with the same settings (62 s or 243 s), which fits, but proves nothing.

The API differed too: one instance here, 2 to 4 with the larger database. So part of the difference may come from the API.

## Where the predictions were wrong
- "Small, pool of 6, 2 workers works": nothing failed, but it was far too slow.
- "Small, pool of 15, 1 worker works": two of three runs had errors.

## Settings that follow
- Keep pools at 6 per instance. 4 workers and 4 API instances then need at most 48 connections.
- Use a larger database than `db-f1-micro` for any class. The smallest size that works was not tested.
- Add workers for speed, with 10 queue places for each.
