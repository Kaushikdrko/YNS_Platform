# YNS improvement plan

**Approved:** 24 December 2026 · **Based on commit:** `1cb8907` · **Status:** in progress

This is the plan to build from. It combines two reviews, which remain useful as background:

- [Product feature roadmap](roadmap.md), cited as **R** (for example, R-F1)
- [Technical backend assessment](technical-overview.md), cited as **A** (for example, A-F1)

Where they disagree with this plan, follow this plan.

## Contents

1. [Start here](#start-here)
2. [Rules for every item](#rules-for-every-item)
3. [Decisions already made](#decisions-already-made)
4. [Work items](#work-items)
5. [Small fixes](#small-fixes)
6. [Before students return](#before-students-return)
7. [Later, optional and excluded](#later-optional-and-excluded)
8. [Still to decide](#still-to-decide)
9. [Build notes](#build-notes)

---

## Start here

**Goal:** students never lose an answer, get feedback that is true to what they said, and practice in interviews that respond to them. The work should also build real backend, AI and infrastructure skills.

**The project is paused for students.** Large changes are safe now, but there is no live usage to measure. Use tests, simulated failures and human-scored examples instead.

### Order of work

| # | Item | Needs first | Main learning | Status |
|---|---|---|---|---|
| 1 | [Champion access](#1-champion-access) | – | Authentication and authorization | Local part done, steps 4 and 5 on hold |
| 2 | [Safe releases](#2-safe-releases) | – | Deployment gates, migrations | In progress (local part only, see below) |
| 3 | [Reliable sessions](#3-reliable-sessions) | 2 | Transactions, idempotency, race conditions | Done |
| 4 | [Truthful feedback](#4-truthful-feedback) | 2 | Grounded AI output | Done |
| 5 | [AI timeouts, retries and logs](#5-ai-timeouts-retries-and-logs) | 2 | Failure handling, latency, cost | Done, except the budget alert, which is on hold |
| 6 | [Scoring worker](#6-scoring-worker) | 3, 5 | Queues, least privilege, Terraform | Local part done. Creating the resources waits for staging |
| 7 | [Evaluation suite](#7-evaluation-suite) | 4, 5 | AI evaluation, human agreement | Checks built and all 40 answers scored. Baseline run next |
| 8 | [Adaptive orchestration](#8-adaptive-orchestration) | 3, 6, 7 | State machines, bounded AI workflows | Done |
| 9 | [Retry and compare](#9-retry-and-compare) | 6, 7 | Attempt modelling, noisy measurement | Built locally. Score-variation calibration awaits item 7 |
| 10 | [Company research](#10-company-research) | 5, 9 | Tool-using agents, LangGraph | Scoped for one LangGraph implementation |

### Staging and deployment are on hold

GitHub Actions is turned off, and the owner has paused all staging and deployment work. Until the owner says otherwise, build and test locally only.

| Item | Build now | On hold |
|---|---|---|
| 1 | Steps 1 to 3 | Steps 4 and 5 (Firebase console, account review) |
| 2 | Migrations, local database tests and one local check command | Workflow changes, deploy checks, comparing with the live schema, rollback practice |
| 5 | Everything except the budget alert | Cloud budget alert |
| 6 | Worker code, queue setting and Terraform files, checked locally | Applying Terraform, switching staging, alerts |

Before Actions is turned back on, finish the held part of item 2, because a push to `main` would deploy again.

### Build order

At most two agents write at once, in one shared folder, and never in the same files. Items 4 and 5 are split because parts of them edit the same session files as item 3.

| Step | Work |
|---|---|
| 1 | Items 1 and 2 together, then the Next.js update |
| 2 | Items 3 and 5a together. 4a starts when 5a is done |
| 3 | 4b, then 5b |
| 4 | Item 7, then pause and reassess |
| 5 | Items 6, 8, 9 and 10, one at a time |

- **4a:** steps 1, 2, 5, 7, 8, 10 and 11, without the on-screen changes. **4b:** steps 3, 4, 6, 9 and 12, plus the "no strengths" message.
- **5a:** steps 1 to 5. **5b:** steps 6 to 8.
- **Item 3** starts by splitting `PracticeSession.tsx` with no behavior change, as its own checkpoint.

### How to pick up an item

1. Check that everything under "Needs first" is done.
2. Read the [rules](#rules-for-every-item), then the whole item, then the files it lists. Line numbers are left out because they will change.
3. Write the tests under "Done when" first where possible.
4. Build the steps in order. Stay within the item's scope.
5. When every "Done when" check passes, update the status above and finish its [build notes](#build-notes) file.

If the code no longer matches this plan, or a step needs a decision that isn't recorded here, stop and ask the owner.

### Words used here

| Term | Meaning |
|---|---|
| **Session** | One mock interview |
| **Turn** | One main question and the student's answer to it |
| **Answer version** | A number that goes up each time an answer changes |
| **Skill** | One of the seven scoring dimensions defined in `planner_prompt.py` |
| **Worker** | The private service that scores answers in the background |

---

## Rules for every item

**Safety**

- **Only the owner commits, merges and pushes.** Agents leave their work uncommitted and stop at a checkpoint.
- Never run tests or experiments against production. Production changes need the mentor's approval.
- Never put answers, resumes, transcripts, emails, tokens or secrets in logs, test data or the build notes.
- Test answers must be synthetic or used with consent.

**Data and AI calls**

- Never hold a database transaction or row lock open during an AI or other network call.
- Any step that can be retried must be safe to run twice.
- Check permissions in the API. The web app's route protection is only a convenience.
- Treat resumes, job postings, answers and web pages as data in prompts, never as instructions.
- Score what the student says, never accent, filler words or delivery.

**Simplicity**

- Use the simplest design that passes the checks. Add a service, library or table only when an item calls for it.
- Old sessions and reports must still open after a data change.

**Commands**

```bash
# API, from yns-platform/yns-api (Python 3.11)
python -m pip install -r requirements-dev.txt
python -m pytest -m "not integration"

# Web, from yns-platform/yns-web (Node 20)
npm ci
npx tsc --noEmit --incremental false
npm run lint
node --test tests/auth-routing.test.cjs
```

---

## Decisions already made

| Topic | Decision | Why |
|---|---|---|
| **Services** | Keep one API and one web app. Add one private scoring worker, with no wider microservices split | One small team. Most slow work is waiting for Gemini, not computing |
| **Editing answers** | Students can edit until the interview ends. After that, a change is a new attempt | Reports always match the answers they describe |
| **Repeated submissions** | Answer versions for turns. An idempotency key only for creating a session | Edits need versions anyway, but a new session has nothing else to identify a repeat |
| **Orchestration** | Plain Python decides the next step and Postgres stores the state | The interview tables already hold the state, so LangGraph would add a second copy |
| **LangGraph** | Used in item 10 | That agent chooses its own tools and loops |
| **Invented quotes** | Code removes and logs them, with no second AI call | We don't yet know how often it happens |
| **Terraform** | New resources only | Importing the live setup risks changing or deleting it |
| **Frontend** | Change only the screens each item needs. The full redesign comes later | Interview and feedback flows must settle first |

---

## Work items

### 1. Champion access

**Why.** Champions can see every student's name, email and activity. Access depends only on whether the email is on a list, not on whether it was verified. `OTP_BYPASS` is off today, but if it were turned on, anyone could register a listed email that has no account yet.

**Files:** `yns-api/app/dependencies.py`, `app/routers/auth_access.py`, `app/routers/auth_otp.py`, `app/config.py`, `tests/api/test_champion_api.py`

**Steps**

1. Require `email_verified` to be true in the token, as well as a listed email. Use one shared check for both the Champion routes and `/auth/champion-access`.
2. Accept only the token's own `email` claim for Champion access. Remove the older `user_metadata` fallback from this check.
3. Refuse the bypass for listed emails, and refuse to start the API in production with the bypass on.
4. In the Firebase console, check whether people can sign up without using our API. Turn that off if possible.
5. If the bypass was ever on in an environment, review accounts created during that time, starting with listed emails.

**Alternative:** Firebase custom claims. They suit complex roles, but need an admin process we don't have.

**Done when**

- [ ] Tests cover verified, unverified, unlisted and missing-email tokens.
- [ ] A wrong code never creates an account when the bypass is off.
- [ ] The bypass never works for a listed email.
- [ ] Every current Champion can still sign in.

**Source:** R section 4, plus the verified-email check found while combining the reviews.

---

### 2. Safe releases

**Why.** A push to `main` deploys even if CI fails. Database changes are applied by hand, so new code can reach a database that isn't ready for it.

**Files:** `.github/workflows/ci.yml`, `.github/workflows/deploy.yml`, `docs/cloudsql-schema.sql`, `docs/migrations/`, `yns-api/tests/integration/`

**Steps**

1. Deploy only after CI passes for the exact same commit. Apply this to manual production releases too.
2. Add a temporary Postgres database to CI and run the Champion database tests that are skipped today. Keep live Gemini tests out of pull requests.
3. Run the existing frontend test and lint in CI.
4. Add Alembic. Compare the live staging schema with `cloudsql-schema.sql`, then create a baseline migration from what is really there. Mark existing databases as already at the baseline instead of re-running it.
5. Test in CI that an empty database can be built from migrations.
6. Before deploying, check that the target database has the migrations the code needs. Stop the release if it doesn't.
7. After deploying, call the health endpoint and one signed-in endpoint.
8. Write short rollback steps in `DEPLOYMENT.md`, and practice them once on staging.

**Migration rule:** add new columns first, deploy code that uses them, and remove old columns in a later release. The previous version of the app must keep working after a migration.

**Alternative:** keep SQL files and add a version table. This is lighter, but gives no help with ordering or generating changes.

**Done when**

- [ ] A failing test blocks deployment of that commit.
- [ ] A missing migration blocks deployment.
- [ ] An empty database builds from migrations in CI.
- [ ] A rollback has been practiced on staging.

**Source:** R-I1, A-F5.

---

### 3. Reliable sessions

**Why.** An answer is saved only after two AI calls succeed. If either fails and the student refreshes, the answer is lost. The student also waits for two results that the page never shows during the interview. Unfinished sessions can't be reopened.

**Files:** `yns-api/app/api/sessions/router.py`, `app/api/sessions/models.py`, `app/services/session_store.py`, `app/models/session.py`, `app/api/reports/router.py`, `yns-web/components/practice/PracticeSession.tsx`, `yns-web/lib/services/interview-assistant.ts`

#### Data changes

| Table | Add | Purpose |
|---|---|---|
| `interview_turns` | `answer_version`, starting at 1 | Detects edits and late scores |
| `interview_turns` | `evaluation_status`: `not_needed`, `pending`, `scored` or `failed` | Shows scoring progress |
| `interview_sessions` | `creation_key`, optional, unique per user | Stops duplicate sessions |

For existing turns: blank answers become `not_needed`, answers with an evaluation become `scored`, and the rest become `pending`.

#### Submitting an answer

The browser sends the question index, the answer and `base_version`, the last version it saw (0 if none). In one short transaction, the API locks the session row, then:

| Situation | Result |
|---|---|
| Session isn't in progress | 409, nothing saved |
| Index is out of range, or skips ahead of the next unanswered question | 422, nothing saved |
| Saved answer has the same text | Return the saved result. This is a retry |
| `base_version` matches the saved version | Save the answer, raise the version, clear the old score |
| `base_version` is out of date | 409, and return the current answer |

Skips follow the same rules, with an empty answer and `not_needed`.

#### Steps

1. Add the columns and fill in existing rows.
2. Build the submission rules above. Save **before** any AI call.
3. Stop calling the interviewer until item 8. Its reply isn't shown today.
4. Move scoring to its own endpoint, `POST /sessions/{id}/turns/{index}/evaluate`. The browser calls it without making the student wait. Item 6 replaces this call with a queue.
5. Save a score only if the answer version hasn't changed since scoring started. Otherwise discard it.
6. Add an endpoint to finish the interview. If the student ends with an unsaved answer, save the answer and finish in **one transaction**. Finishing twice returns the same result. Submitting the last question no longer finishes the interview by itself, so that answer can still be edited.
7. Lock answers once the session is finished.
8. Replace the open-ended status update with a typed request that only allows abandoning an unfinished session.
9. Before writing a report, score any `pending` answers. If one still fails, say so in the report instead of silently leaving it out. Return the saved report if one exists.
10. Accept an `Idempotency-Key` header when creating a session. The same user and key return the same session.
11. Return the plan, answers, versions and statuses from `GET /sessions/{id}`, and add a way to find a student's unfinished session.
12. In the web app: resume an unfinished interview, reopen earlier answers for editing, and show clear saving, saved and failed states.
13. Keep unsent drafts in local storage by session and question. Clear them after saving and on sign-out, because devices may be shared.
14. Limit answers to 10,000 characters.

**Known limit:** two session requests with the same key at the same moment may both pay for planning, but only one session is saved.

**Alternatives:** an idempotency key alone doesn't catch late scores or conflicting tabs. A claim-and-expiry system would prevent rare duplicate AI calls, but isn't worth the recovery code.

**Done when** (use real Postgres and a fake AI provider)

- [x] Twenty identical submissions at once create one answer at version 1.
- [x] A retry after a lost response returns the saved answer.
- [x] A late score for version 1 never appears on version 2.
- [x] An out-of-date tab gets a conflict and doesn't overwrite anything.
- [x] A forced failure while finishing never leaves the last answer saved without the finish, or the reverse.
- [x] An AI timeout never loses an answer.
- [x] Refreshing at any question restores the interview.
- [x] Negative and too-large indexes are rejected without an AI call.

**Source:** R-F3, A-F1, A-F4.

---

### 4. Truthful feedback

**Why.** The report must quote the student, but the model sees only the first 80 characters of each answer. It must also list two or three strengths, even when there are none. The student's purpose, central to YNS, is never collected.

**Files:** `yns-api/app/core/prompts/`, `app/core/schemas/`, `app/core/assistants/`, `app/services/profile_store.py`, `app/services/session_store.py`, `app/services/resume_upload.py`, `app/routers/resumes.py`, the onboarding form, and the feedback and history components in `yns-web/components/`

**Steps**

1. Give the report writer full answers and the evaluator's scores and quotes.
2. Allow zero strengths in evaluations and reports. Show a helpful message when there are none.
3. Return report strengths and growth areas as `text`, `quote` and `question_id`, so code can check each quote. Keep displaying old reports, which store plain text.
4. Check every quote against the answer. Ignore differences in spacing, letter case and quotation-mark style. Remove a quote that doesn't match, and log only that it happened.
5. Use the seven existing skills as a fixed list for **new** plans and evaluations. Keep reading old sessions with other names.
6. Base the dashboard focus area on the student's lowest-scoring skill instead of matching AI-written sentences. It currently reads growth areas as plain text, so step 3 would break it.
7. Ask one optional onboarding question, *"What problem do you want to solve?"* Pass the answer to the planner, evaluator and report writer. If it's blank, tell them it's unknown.
8. Pass the high school interview type to all three as well. Stop labelling intended majors as target roles and colleges as interests.
9. Replace the hardcoded backup questions with a retry screen. Those answers are never saved today.
10. Remove instructions to call `submit_session_plan`, `submit_turn_evaluation` and `submit_session_report`. Those tools don't exist.
11. Limit resume size on the server, checking while reading the file.
12. On the feedback page, show each skill separately with its quote.

**Alternative:** ask the evaluator to correct bad quotes. Add one correction attempt only if item 7 shows the problem is common.

**Done when**

- [ ] Every quote shown as a quote exists in the matching answer.
- [ ] A session with only weak answers can produce a report with no strengths.
- [ ] A long answer's ending can appear in the report.
- [ ] Admissions and scholarship interviews send different context to the planner.
- [ ] A failed plan shows a retry screen, never unsaved questions.
- [ ] Old sessions and reports still open.

**Source:** R section 4 quick corrections, R-S1, R-S2.

---

### 5. AI timeouts, retries and logs

**Why.** AI calls have no timeout, and every error is retried once immediately, even when a retry can't help. The error text is also sent back to the model. Today's logs can't explain a slow answer or give the cost of a session.

**Files:** `yns-api/app/services/gemini_client.py`, `app/main.py`, `app/middleware/`, `requirements.txt`

**Steps**

1. Pin `google-genai`. Read that version's own timeout and retry behavior, so retries don't multiply.
2. Give each AI task a total time limit that covers all attempts.
3. Handle errors by type:

| Error | Response |
|---|---|
| Rate limit or temporary failure | Wait briefly with some randomness, then retry within the time limit |
| Output doesn't match the schema | One retry with a short, safe message |
| Bad request or permission error | Stop at once |
| Time limit reached | Stop and record a timeout |

4. Give every request an ID and include it in every log line and error response.
5. Log each AI attempt as structured data: request ID, task name, prompt version, model, duration, tokens, attempt number and result.
6. Save the prompt version and model with each evaluation.
7. Add a per-student daily session limit with a clear message, and a monthly cloud budget alert. Choose both numbers after measuring a normal session.
8. Record the baseline: typical (p50) and slow (p95) answer times, and cost per session.

**Alternative:** OpenTelemetry tracing. Add it only if these logs can't explain slow requests after item 6.

**Done when**

- [ ] A fake provider covers each error type, with the expected number of attempts.
- [ ] No call exceeds its total time limit.
- [ ] Given a request ID, you can say which step was slow.
- [ ] Logs contain no student content.
- [ ] Baseline speed and cost are in the build notes.

**Source:** R-I2, R-I4, A-F6, A-F8, A-H3.

---

### 6. Scoring worker

**Why.** After item 3, scoring depends on the browser staying open. A queue lets scoring finish after the student leaves, retries failures and limits pressure on Gemini.

**Files:** new worker entry point in `yns-api/app/`, new `yns-platform/infra/`, `.github/workflows/deploy.yml`, `docs/DEPLOYMENT.md`

```mermaid
flowchart LR
    B[Browser] --> A[API]
    A -->|1. save answer| D[(Postgres)]
    A -->|2. add task| Q[Cloud Tasks]
    Q --> W[Private worker]
    W --> G[Gemini]
    W -->|save if version matches| D
```

#### Worker rules

- It uses the same code and image as the API, but starts a separate small app.
- Only Cloud Tasks can call it. Cloud Run checks this before our code runs.
- A task contains the session ID, question index and answer version, never the answer itself.
- It skips the AI call if the answer has changed, is already scored, or its interview already has a report.
- Temporary errors return a failure so the queue tries again. Permanent errors mark the answer `failed` and return success, so it stops.
- Duplicate tasks are normal. The version check makes them harmless.

#### If adding a task fails

The answer is already saved, so the submission still succeeds and the answer stays `pending`. Finishing the interview queues any pending answers again. If scoring is still pending after a short wait, the report step scores it directly, as in item 3.

#### Terraform

| Terraform manages | Terraform does not manage |
|---|---|
| The task queue | The existing database, API and web services |
| The worker service | The worker's image, which the deploy pipeline updates |
| Service accounts for the worker, the task caller and the web app | Secret values, which stay in Secret Manager |
| Permissions for those accounts | Existing permissions |

1. Store Terraform's state in a private, versioned bucket.
2. Only **add** permissions, using `..._iam_member` resources. The `_binding` and `_policy` kinds can remove existing access.
3. Tell Terraform to ignore changes to the worker's image. Otherwise it will undo deployments.
4. Give the web app its own account with no backend permissions. It currently shares the API's account, which has Firebase admin and secret access.
5. Give the worker only what it needs: the database, its connection secret and Gemini.
6. Let the deploy account use the new accounts. `DEPLOYMENT.md` describes the error you'll see if this is missing.
7. Review the planned changes before every apply. Stop if anything existing would be changed or deleted.

#### Steps

1. Build the worker and test it locally by calling it directly.
2. Add a setting that chooses between direct scoring and the queue, so local development needs no cloud queue.
3. Create the resources on staging with Terraform, then switch staging to the queue.
4. Move the web app to its own account.
5. Show "Scoring in progress" on the feedback page and refresh until it's done.
6. Run a small load test with a fake AI provider. Use it to set the queue's rate, the maximum number of worker instances and the database connection limit.
7. Add an alert for old pending answers and repeated failures.

**Tradeoffs:** another service to deploy, and Terraform covering only part of the setup. We accept both because staging and production need the same resources, and today's setup is done by hand.

**Alternative:** keep the browser-triggered scoring from item 3. It's simpler, but stops when the tab closes.

**Done when**

- [ ] Closing the tab right after submitting still produces a score.
- [x] Delivering a task twice saves one score.
- [ ] Stopping the worker mid-task leads to a successful retry.
- [ ] Public requests to the worker are refused.
- [ ] The web app still works with its own account.
- [ ] The queue, worker and permissions can be rebuilt from code.
- [x] Load-test results and chosen limits are in the build notes.

**Source:** R-I3, R-I5, A-F9, A-H1, A-H2.

---

### 7. Evaluation suite

**Why.** Nothing shows whether the feedback is accurate, consistent or fair. A prompt or model change could make it worse without failing a test.

**Files:** new `yns-api/evals/`, `app/core/prompts/evaluator_prompt.py`, `app/core/schemas/evaluation.py`

**Steps**

1. Write a one-page scoring guide with weak, average and strong examples for each skill.
2. Collect 40 synthetic or consented answers covering high school, college and recent-graduate students, with a range of quality.
3. The owner scores all 40 **before seeing any AI score**, then re-scores about 10 a week later without looking at the first scores. There is no second scorer.
4. Set aside about 15 of the 40. Never use them while adjusting prompts.
5. Write pairs of answers with the same content but different style: filler words, informal wording, dialect and non-native phrasing.
6. Agree on the acceptable style difference **before** running the test, and record it. A suggested limit is an average of 0.25 points on the five-point scale.
7. Build the checks:

| Check | Question it answers | When to run |
|---|---|---|
| Quotes and format | Are quotes real and skills valid? | Every pull request, using saved outputs |
| Stability | Does the same answer get a similar score each time? | When a prompt or model changes |
| Style | Does speaking style change the score? | When a prompt or model changes |
| Human agreement | Is the AI as close to the owner as the owner is to their own earlier scores? | When a prompt or model changes |
| Regression | Is the new version worse than the current one? | When a prompt or model changes |

8. Record a baseline for today's evaluator.
9. Add example answers to the evaluator's prompt, and calculate the overall score in code as the average of the skill scores. Compare the result with the baseline.

**Limits:** 40 answers show only large differences. Always report the sample size. Results reflect one person's judgment, so say so in every report. Scores made by another AI are never called human scores.

**Optional experiments, only after the baseline**

- Score each skill in a separate call.
- Score twice and compare, or have agents debate borderline scores.

Keep one only if it agrees with human scores clearly better, for a reasonable cost.

**Done when**

- [ ] One command produces a report comparing two prompt versions.
- [ ] The style difference is within the agreed limit.
- [ ] AI-to-owner agreement and the owner's own consistency are both recorded.
- [ ] At least one prompt or model decision was made from the results.

**Source:** R-F2, R section 4 style-bias check.

---

### 8. Adaptive orchestration

**Why.** Real interviews depend on follow-ups such as "What was *your* part in that?" The interviewer prompt already chooses between moving on, probing and redirecting, but the app ignores it.

**Files:** new controller module in `yns-api/app/core/`, `app/core/assistants/interviewer.py`, `app/core/prompts/interviewer_prompt.py`, `app/core/assistants/planner.py`, `app/api/sessions/router.py`, the interview, feedback and history components in `yns-web/components/`

```mermaid
flowchart TD
    Q[Ask a main question] --> S[Save the answer]
    S --> I[Interviewer suggests a step]
    I --> C{Code checks the limits}
    C -->|probe or redirect allowed| F[Ask one follow-up]
    F --> R[Save the reply]
    R --> N[Queue scoring, then move on]
    C -->|move on| N
    N -->|questions left| Q
    N -->|none left| E[Ready to finish]
```

**Rules**

- The AI suggests a step. **Code makes the decision.**
- Allow at most one follow-up per question and three per session.
- If the interviewer fails or is too slow, move on. The interview must never get stuck.
- Never wait for scoring.
- A student can skip a follow-up.
- Once a follow-up is asked, the main answer is locked. The student can correct it in the reply.

**Steps**

1. Add a table for follow-ups, with one row per turn and sequence number. Store the question, the reason and the reply.
2. Write the controller as a plain function: current state and AI suggestion in, next step out. It makes no network or database calls, so it's easy to test.
3. Save the chosen follow-up, so a retry or refresh returns the same question.
4. Bring back the interviewer call after the answer is saved. Give it the next main question so it can avoid repeating it in a follow-up. When moving on, show the next question directly.
5. Score the whole exchange once, after it ends. Adding a reply raises the answer version, so any earlier score is discarded.
6. Reduce the default from eight main questions to six.
7. Show follow-ups in the interview, feedback and history pages.
8. Label a small set of vague and complete answers, then check that the interviewer probes the right ones.
9. Before release, run full interviews with five simulated students: vague, rambling, nervous, hostile and strong. Look for repeated questions, loops and dead ends. This tests the flow, not whether students learn.

**Alternative:** LangGraph can pause for a student and save its progress in Postgres. Here it would duplicate state we already store. Reconsider it if the controller becomes hard to read.

**Done when**

- [x] Vague answers usually get a relevant follow-up, and complete answers usually don't. Agree on a target before testing.
- [x] No session exceeds its limits, even with failures and repeated requests.
- [x] Refreshing during a follow-up restores it.
- [x] An interviewer failure moves to the next question.
- [x] Simulated interviews finish without loops.

**Source:** R-F1. The separate evidence table and AI revision loop were removed.

---

### 9. Retry and compare

**Why.** Feedback is currently the end of the journey. Students need a way to act on it.

**Files:** new attempts table, session routes, the worker, `yns-web/components/practice/InterviewFeedbackPage.tsx`, `FeedbackQuestionCard.tsx`

**Steps**

1. Add a table for new attempts, linked to the original turn. Never change the original answer, its score or its report.
2. Add "Try this answer again" beside each question's feedback.
3. Score attempts with the same worker and prompt version rules.
4. Show both answers side by side by skill, each with its quote.
5. Hide score changes smaller than the normal variation measured in item 7.
6. Coach, don't write the answer. Ask "What changed because of your work?" instead of giving a finished response.
7. Keep attempts out of dashboard averages.

**Alternative:** repeat the question in a new session. This is simpler, but students can't compare.

**Be honest about results:** a better second attempt shows revision, not lasting skill.

**Done when**

- [x] A student can retry from the feedback page and compare both attempts.
- [x] The original session and report never change.
- [ ] Small score differences aren't shown as progress. The comparison withholds numeric changes until `ATTEMPT_SCORE_VARIATION` is set from item 7. Tests cover the cutoff with a configured value.

**Source:** R-F4.

---

### 10. Company research

**Why.** Give students a short, sourced employer brief to prepare for a job-posting interview.

**Files:** new research module in `yns-api/app/`, reusing the network protection in `app/services/job_posting_import.py`

**Steps**

1. Build one LangGraph agent with two tools, search and read a public page. Call Gemini through `call_gemini()`.
2. Enforce limits on searches, page reads, model calls, graph steps, time and cost in code.
3. Write a short brief with a source link for every claim. Use only pages actually read for evidence. Say "Not enough information found" when the evidence is thin or the employer is ambiguous.
4. Test offline first. Check the resulting briefs on five employers, including a small employer and employers with similar names. Record source support, usefulness, latency and cost.
5. Add the brief to job-posting practice without making students wait for research to start the interview. The planner can use the brief if it is ready when the interview starts.

**Rules**

- Reuse the protection that blocks private network addresses, including after redirects.
- Treat pages as untrusted. Instructions found on a page must not change what the system does.
- Send only the company name and job title. Never send resumes, answers or student details.
- The planner may use the brief. **The evaluator never sees it**, so students aren't marked down for missing something found online.

**Done when**

- [ ] Every claim is supported by its source on the test companies.
- [ ] Test pages containing malicious instructions don't change behavior.
- [ ] The agent stays within its limits, including when calls fail or run slowly.
- [ ] The evaluation results and launch decision are in the build notes.

**Source:** R-F6.

---

## Small fixes

These are independent. Do them whenever convenient, but only after item 2 if they change the database.

| Fix | What to do | Done when |
|---|---|---|
| **History queries** (done) | Use the existing `get_turns_for_sessions` for the normal list, not only for search | The number of queries stays the same for 10 or 100 sessions |
| **Speech status race** (done) | Change a job's status only if it is still in an allowed earlier status. If another request won, return its result | A finished or cancelled job never changes, even when polling and cancelling overlap |
| **Stuck recordings** (done) | Treat a job left `pending` for several minutes as failed. Today it can block new recordings in that session for up to 24 hours | A crashed upload no longer blocks recording |
| **Audio deletion** | Confirm the voice bucket really has the one-day deletion rule mentioned in migration `003` | The rule is verified in each environment, or added |
| **Next.js security** | Update from 14.2.15 to the latest 14.2 release | Type checks and main pages pass |

**Source:** A-F2, A-F3, A-F7, plus the Next.js update.

---

## Before students return

- [ ] Item 1 is complete, and `OTP_BYPASS` is confirmed off.
- [ ] Items 2 to 5 are complete.
- [ ] The style check in item 7 passes.
- [ ] A verified sender domain delivers real sign-up codes.
- [ ] YNS has named someone responsible for student privacy, with qualified advice. Some users may be minors.
- [ ] Consent, data export, deletion and retention rules are agreed and built.
- [ ] The production database and sign-in migration in [migration.md](../migration.md) is approved and complete.

---

## Later, optional and excluded

### Later

| Idea | Bring it back when |
|---|---|
| Full frontend redesign, design system, home, onboarding and history pagination | Item 9 is done |
| Story bank | Students are active. This is the first feature to reconsider |
| Live voice, skill profiles, audience tracks, Champion review | There are active students, and people to review the results |
| Tracing | Logs can't explain slow requests |
| Faster voice transcription: another service, live streaming, or a direct call for clips under a minute instead of upload-and-poll. Compare speed, cost, accuracy across accents, and privacy. Low priority, may not happen | Students use voice often, or say the wait bothers them |

### Optional

| Idea | Try it when |
|---|---|
| Requirement map and saved job postings (R-F5) | Items 7 and 8 are done |
| Changing the remaining questions mid-interview | Scores are trustworthy and orchestration is stable |
| Streaming replies, or using different models for different tasks | Measurements show a real speed or quality problem |

### Excluded

| Idea | Why | Reconsider when |
|---|---|---|
| Wider microservices, Kubernetes | They add network failures and operations with no current benefit | Separate teams or very different scaling needs |
| Semantic caching | Similar answers can deserve different scores, and feedback could reach the wrong student | A shared, non-personal question feature |
| Vector database | A session's material fits in one prompt | A large library that normal search handles poorly. Try `pgvector` first |
| Fine-tuning | There are no human-scored answers to train on or test with | Several hundred scored answers, and prompting has stopped improving |
| Self-hosted models, context caching | No benefit with the current hosted model and short prompts | Costs or prompt sizes change greatly |
| Full Terraform import | Risk to the live setup | A production launch needs it |
| Full speech recovery system, upload memory work | The remaining risk is small. Valid recordings are at most about 9.6 MB | The deletion rule or real usage proves otherwise |
| Summary tables, canary releases, profile caching | No measured need | Measurements show one |

---

## Still to decide

| Question | Needed for | Suggested answer |
|---|---|---|
| What is the resume size limit? | 4 | 5 MB |
| How many sessions per student per day? | 5 | 10. A session costs about 2 cents, without voice |
| Which search provider should we use? | 10 | Compare price and terms at that time |
| Who owns student privacy? | Reopening | A named YNS leader |

---

## Build notes

Private notes for studying the project after it is built. They live in `yns-platform/docs/build-notes/`, which git ignores: one file per item, with an index in its `README.md`.

While building, record only what the code can't show later: decisions and rejected options, bugs and wrong guesses, surprises and measurements. Aim for about a page per item, and more for items 3, 6, 7 and 8. Copy `_template.md` in that folder to start.
