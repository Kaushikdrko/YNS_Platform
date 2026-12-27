# Item 13b, session C: results of tests 3, 6 and 7, and the check of the model

26 December 2026, on staging, with the larger database (2 vCPU, 7.5 GB). **Gemini was simulated.** Three runs of each setup, all valid, and no student request failed. The session ran in two parts, because Firebase sign-in was briefly down.
The predictions are in [expected.md](expected.md). Each run has a client file (`NAME.md`) and a server file (`NAME.server.md`). Every start from zero was a real one: the worker (and in test 7 the API) started during the run.

"Written" is when the worker saved the report. "Read" is when the student's page had it.

## The main finding: the queue speeds up in steps
Cloud Tasks does not start at the limit we set. After a quiet time it sent tasks at these speeds, in all three bursts:

| Seconds since the first task | Tasks a second |
|---|---|
| 0 to about 35 | 1 |
| to about 65 | 5 |
| to about 90 | 10 |
| after that | about 15 (all the workers could take) |

- The limit was 20 a second. While the queue sent 1 a second, the one running worker had 2 to 4 of its 10 places in use. **So the queue held the class back, not the workers.**
- Google [documents](https://docs.cloud.google.com/tasks/docs/manage-cloud-task-scaling) that an idle queue speeds up gradually, but gives no numbers for it. These are ours, and Google may change them.

## Test 3: burst and steady

| 90 finishes in 10 s, 6 unscored answers each, up to 4 workers | Half read within | Last read after |
|---|---|---|
| Warm workers, queue just used (`test4-large-pool6-w4`) | 41 s | 42 s |
| Workers from zero, queue quiet for 16 minutes | 107, 113, 112 s | 111, 124, 114 s |
| Predicted from zero | - | 52 to 61 s |

- The first worker was ready within 5 to 13 s. Most of the extra minute came from the queue.
- **Steady, 0.5 finishes a second for 15 minutes:** the same slow start made reports in the first two minutes take up to 50 s to write. After minute 3, 95% were written within 7.8 s (predicted: 10 s). 2 workers did nearly all the work, as predicted.
- One score of 8,100 waited 50 s with no error. Not explained.

## Test 6: keep one queue

| 50 finishes, 1 worker, same total limits | Tasks a minute | Half written within | 95% within |
|---|---|---|---|
| One queue | 212, 215, 209 | 90, 89, 93 s | 91, 90, 94 s |
| Predicted | - | 90 s | 93 s |
| One queue each | 119, 114, 116 | 94, 86, 90 s | 164, 172, 167 s |
| Predicted | - | 91 s | 162 s |

With two, a report starts 0.2 s after its last score, but the scores wait for half of the places while the other half is mostly empty.

## Test 7: one student

| | Report read after | The API's start | The worker's start |
|---|---|---|---|
| From zero | 37, 24, 30 s | 15, 9, 16 s | 12, 5, 5 s |
| One warm instance of each | 8.6, 8.6, 8.4 s | - | - |

A warm start saves 16 to 29 s (predicted: 10 to 20). At least half of that is the API.
**In normal use the worker doesn't go cold,** because the sweep calls it every 2 minutes. The sweep was paused here. So a warm API instance (about $10 a month) is the one that would help, and only for the first visitor after a quiet time.

## The check of the model

90 finishes, 1 unscored answer each, 2 workers. Predicted: half written within 15.5 s. It counts from 12.4 to 18.6 s.

| Queue limit | Half written within | What the queue sent |
|---|---|---|
| 10 a second | **16.8**, 24.0, 23.8 s | about 7 a second, then exactly 5 in the two slow runs |
| 100 a second | 23.7, **16.9**, **17.5** s | exactly 5 a second for 29 s in the slow run, then about 7 |

- **Three of six runs were within 20%.** The other three were on the queue's step of 5 a second. The model had assumed that the queue is never the limit.
- **A higher limit does not remove the steps.** So it is not a fix, and we don't recommend one.
- **The page adds to the wait.** It checks for the report less and less often, up to every 10 s. In the slow runs students read it about 7 s after it was written.

## Settings that follow
- One queue. Up to 4 workers, 10 places each, a limit of 5 a second for each worker.
- See [capacity-model.md](capacity-model.md) for class sizes.
- Not tested: a class whose answers were scored during the interview, which keeps the queue in use before they finish. That is the normal case, and should avoid the slowest step.
