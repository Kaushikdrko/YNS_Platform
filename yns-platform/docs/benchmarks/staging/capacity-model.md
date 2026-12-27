# Capacity model: classes of 30, 100 and 300

From the scaling tests of 25 and 26 December 2026. **Gemini was simulated,** with the real one's times of 24 December. Real quota limits were not tested.

## What each part can do

| Part | Most it can do | Reached first |
|---|---|---|
| Worker, 10 tasks at once | 214 tasks a minute. Twice the workers, twice the speed (428 and 835 measured) | Its 10 places |
| The queue | 1 task a second after a quiet time, then 5, 10 and more, over about 90 s | **This, for the first class after a quiet time** |
| API, 20 requests at once | About 4.6 interview starts a second for each instance | Its 20 places. With no more instances allowed, saving fails too |
| Database, 2 vCPU | At most 26% of its processor used in test 1, and 400 connections | Not reached |
| Smallest database (`db-f1-micro`) | Too slow for a class at any setting | Its connections, then its speed |

**Reports a minute for one worker = 214 ÷ (answers still to score + 1).** With 1 left, about 107. With 6 left, about 30.

## Classes
All students finish within 10 seconds, with 1 answer still to score, which is the usual number. Seconds until half of the reports are written, and until the last one is.

| Students | 1 worker | 2 workers | 4 workers | 4 workers, after a quiet time |
|---|---|---|---|---|
| 30 | 9 / 19 | 5 / 15 | 5 / 15 | 34 / 42 |
| 100 | 38 / 55 | 18 / 29 | 7 / 18 | 56 / 69 |
| 300 | 121 / 164 | 59 / 83 | 28 / 43 | 89 / 104 |

These are calculated, not measured. Students see a report up to 4 s after it is written (up to 10 s when these tests ran; changed on 26 December). The extra checks were not load tested.

- **How good is it?** For 90 students and 2 workers it said 15.5 s. Three of six runs came within 20% (16.8 to 17.5 s). The other three took about 24 s, because the queue sent only 5 tasks a second.
- **The last column is rougher.** The queue's steps were read from the same three bursts it is compared with (it gives 107 s for the last report, measured 113 to 126 s), so it has not been tested on new data.
- **Which column will a real class see?** Probably between the two. Answers are scored during the interview, so the queue is in use before the class finishes. Not tested.

## Settings: the same for all three
Instances cost nothing while there are none, so a higher maximum is only used when it's needed.

| Setting | Value | Why |
|---|---|---|
| Workers | 0 to 4 | 300 students in under a minute with a busy queue |
| Queue | One. 40 at once, 20 a second | 10 at once for each worker. A second queue was slower, and a higher rate didn't help |
| API requests at once | 20 | The only limit that added instances in time |
| API instances | 0 to 10 | Never 20 requests with few instances: saving failed. One warm instance (about $10 a month) saves the first visitor 9 to 16 s |
| Connections per instance | 6 (3 + 3) | 10 API and 4 workers need 84 |
| Database | 2 vCPU, 7.5 GB (about $100 a month) | The smallest one is too small. Sizes between them were not tested |

**If the wait after a quiet time matters,** the cheapest help is to have the page check more often once a report is close. Fewer, larger tasks would shorten the queue's slow start, but that is a bigger change, and nothing shows yet that real classes need it.
