# Architecture reference

How the platform fits together. Rules and commands are in the root `AGENTS.md`.
Parts of this were written during the Supabase migration, so trust the code if
they disagree.

---

## Data model (Cloud SQL Postgres, no RLS — staging)

```
app_users            user_type (high_school|college_student|recent_graduate CHECK),
                      onboarding_completed, created via POST /api/onboarding/submit
career_profiles      shared by BOTH career and high-school flows:
                      major/target_field/target_level/skills (career)
                      grade_level/intended_major/colleges_preparing_for/
                        interview_type (high school)
                      problem_to_solve (optional, both flows)
                      target_level CHECK: internship|entry_level|junior|mid_level|senior
job_postings         optional, one row per user, filled if prepping for a specific job
resumes              file metadata + storage_path; extracted_text populated by
                      /api/resume/parse (Gemini-based parsing, not a local PDF lib)
onboarding_status     tracks wizard completion
weekly_goals         each user's weekly practice goal
speech_transcription_jobs  temporary voice transcription jobs
signup_otp_codes     sign-up email-verification codes (hashed, 10 min TTL) — not
                      part of the original Supabase schema, added in Phase 3
interview_sessions   user_id, session_type, status, session_plan (jsonb SessionPlan),
                      started_at, completed_at, creation_key (unique per user)
interview_turns      session_id, turn_index, question (jsonb), answer_text,
                      answer_version, evaluation_status, evaluation (jsonb),
                      evaluation_source (jsonb),
                      unique(session_id, turn_index)
interview_follow_ups  turn_id (deleted with its turn), sequence, kind
                      (probe|redirect), question, reply_text (null while open,
                      blank when skipped), created_at, replied_at,
                      unique(turn_id, sequence)
session_reports      session_id (PK), overall, category_breakdown, strengths,
                      growth_areas, recommended_next_steps, unscored_turns
                      (jsonb), generated_at
```

No RLS on Cloud SQL (it's a Supabase-only feature, `auth.uid()` doesn't
exist here) — `docs/cloudsql-schema.sql` is the real schema, `docs/schema.sql`
is stale. Authorization for every table above is enforced entirely by
`app/dependencies.py`'s `require_*`/ownership checks — there is nothing
underneath to catch a miss, so any new endpoint needs one of those
dependencies explicitly (see migration.md's Phase 3 authz audit for how this
was verified across every existing endpoint).

**Every table is on Cloud SQL** — `app_users`/`career_profiles`/`job_postings`/
`resumes`/`onboarding_status` (SQLAlchemy/`DATABASE_URL`,
`app/services/profile_store.py` for the AI-routers' access to these tables)
plus `interview_sessions`/`interview_turns`/`session_reports`
(`app/services/session_store.py`, same pattern). `yns-web`'s writes go
through `yns-api` endpoints (`POST /api/onboarding/submit`,
`POST /api/resumes`, `POST /api/job-postings` — no direct Postgres access
from the frontend at all). Resume *file bytes* go through
`app/services/resume_storage.py`: the folder in `RESUME_STORAGE_DIR` when it
is set (local runs), otherwise Supabase Storage (not part of this migration).
`app/services/supabase_client.py` is now Storage-only.

---

## Onboarding

**Frontend:** `components/onboarding/OnboardingForm.tsx` — a react-hook-form +
zod wizard, 5 steps for college/recent-grad, 4 for high school (name/type →
career or school details → skills/activities + optional resume upload →
optional job posting/prompt → review + submit). Validation in
`lib/validations/onboarding.ts`, types in `types/onboarding.ts` (there is no
`types/api.ts` — other services define types inline).

Submit path (Phase 3, was direct-to-Supabase writes): form packs a JSON
payload (resume file stripped) + the raw `File` into `FormData`, calls
`submitOnboarding(formData)` in `app/actions/student.ts` — no longer a
Next.js Server Action, a plain client function (since `yns-web` has no
server-side Firebase session to act as) that attaches a Firebase bearer
token and calls `POST /api/onboarding/submit`. That endpoint
(`app/routers/onboarding.py`) upserts `app_users` → upserts
`career_profiles` → optionally upserts `job_postings` → upserts
`onboarding_status` → sets `app_users.onboarding_completed = true`, all in
one transaction. The API trims the optional `problem_to_solve` before checking
its 500-character limit. A blank value keeps the earlier one.
The profile is committed before the resume: if a resume was
given, its file is then stored, a `resumes` row is saved, and a
**best-effort** parse runs. A failed upload saves no row and returns success
with a `warning`.

Both upload routes refuse a resume over 5 MB, checked while the handler reads it
(`read_upload` in `app/services/resume_upload.py`). In onboarding the profile is
still saved and the warning says why.

`lib/services/resumes.ts` (`uploadResume`) calls the equivalent
`POST /api/resumes` for `components/profile/NextStep.tsx` (post-onboarding
resume re-upload widget) — same upload+insert+parse logic, shared
server-side via `app/services/resume_upload.py`.

**Backend resume parsing:** `app/api/resume/router.py` → `POST
/api/resume/parse` (auth required). Downloads the PDF from Storage via
service role, then `resume_parser.py` sends the raw bytes to Gemini directly
as a `Part.from_bytes(mime_type="application/pdf")` content part with
`response_schema=ResumeFacts` — Gemini does extraction *and* structuring
in one call, no local PDF library involved. Writes `raw_text`/`experiences`/
`skills`/`education` back to `resumes.extracted_text` (via
`app/services/profile_store.py`, Cloud SQL — not `supabase_client.py` since
Phase 3).

**Backend onboarding reads:** `app/routers/*.py`, all mounted under `/api`,
plain SQLAlchemy. All now require a Firebase bearer token
(`app/dependencies.py`): unscoped list endpoints require
`require_admin_user`, single-user endpoints require `get_current_student` +
`require_user_ownership(user_id, current_user_id)`:
- `users.py` — `GET /api/users`, `GET /api/users/{id}` (includes
  `onboarding_completed` since Phase 3 — it existed in the DB but wasn't
  mapped/exposed before)
- `onboarding.py` — `POST /api/onboarding/submit` (Phase 3, see above)
- `career_profiles.py` — `GET /api/career-profiles(/user/{id})`
- `high_school_profiles.py` — same table, filtered `grade_level IS NOT NULL`
- `job_postings.py` — `GET /api/job-postings/user/{id}`, `POST /api/job-postings`
  (upsert for the current user, Phase 3)
- `resumes.py` — `GET /api/resumes/user/{id}`, `POST /api/resumes` (upload,
  Phase 3)
- `user_skills.py` — `GET /api/user-skills/user/{id}`
- `onboarding_summary.py` — `GET /api/onboarding-summary/{user_id}`,
  aggregates everything into one payload with a generated
  `ai_context.candidate_summary` string + `has_resume`/`has_job_posting`/
  `has_skills` flags. Backs `ProfileSummaryCard` via
  `lib/services/profile-summary.ts`.

---

## Interview assistants (`yns-api/app/core/assistants/`)

Each is a typed Python function returning a validated Pydantic model, sharing
data through Cloud SQL (not direct calls between each other).

1. **`planner.py` — question planner.** Input: `StudentProfile` + resume
   facts, `session_type` (behavioral|technical|mixed). Output: `SessionPlan`
   (six `PlannedQuestion`s by default, eight in older interviews: category, difficulty, text, intent,
   rubric_focus). Rules: 1 warmup + 1 stretch + 2-3 YNS values questions
   ("What problem do you want to solve?"), never "tell me about yourself,"
   reference real resume items.
   - `StudentProfile` assembly (`profile_store.build_student_profile`):
     career flow: `target_role` ← `target_job_title`/`target_field`, `major`,
     skills (held in `interests`), `target_level`. High school: `major` ←
     `intended_major`, `target_colleges`, `interview_type`. Both:
     `problem_to_solve`, and `resume_facts` ← `resumes.extracted_text`.
   - The planner, evaluator and report writer describe the student with the
     same block (`core/prompts/shared.py`), which says the purpose is unknown
     when blank. Supplied text goes between `<data>` tags and is never treated
     as instructions.

2. **`interviewer.py` — conversational interviewer.** Asked after an answer is
   saved. Input: the question, the answer, the last 3 answers with their
   follow-ups, and the next main question. Output: `InterviewerResponse`
   (`action`: ACKNOWLEDGE_AND_ADVANCE|PROBE|REDIRECT, `response_text`). It only
   suggests: `core/interview_controller.py` decides (see "Follow-up questions"
   below). It never praises, grades, advises or mentions how the student speaks.
   `python -m evals.follow_ups.run` checks it against 24 labelled answers.

3. **`evaluator.py` — scores one answer,** after it is saved (see "Saving and
   scoring answers" below). Output: `TurnEvaluation` (scored
   rubric dimensions 1-5 w/ rationale + quote, overall, 0-2 notable
   strengths, 1-2 gaps). **Never scores delivery/filler words/accent — substance
   only.**

4. **`reporter.py` — full session report,** once at completion. Output:
   `SessionReport` (overall, category_breakdown, 0-3 strengths, 2-3 growth
   areas, 3 concrete next steps). Each strength and growth area is `text`,
   `quote` and `question_id` (the question's number, from 1). It is given each whole answer with the evaluator's
   skill scores, rationales and quotes. Question labels use positions in the original interview.
   Code checks every evaluation and report quote against the answer before
   saving (`core/assistants/quotes.py`); spacing, case, quotation-mark style and
   an ellipsis at either end and added
   end punctuation are allowed, and anything else is removed, keeping
   the text. Saved evaluations are checked again when read. Quoted
   passages inside feedback prose are only counted in the log. Old reports store
   strengths and growth areas as plain text and still load. 2nd-person, warm-but-direct,
   never sycophantic, never vague ("good communication" fails the bar).

**Not one of the four, but also lives here and also calls Gemini:**
`job_posting_parser.py` — parses a stored job posting's raw text into
`JobPostingFacts` (required/preferred skills, responsibilities, seniority
signals). Not called at session-plan build time directly; lazily invoked
and cached from `sessions/service.py::load_profile` the first time a
session uses an unparsed job posting, then the parsed facts are persisted for
reuse. A high school profile uses a saved posting only when the request selects
it by ID. The resume parser treats the attached PDF as supplied data.

**Skills:** seven, defined in `planner_prompt.py` and listed as `Skill` in
`core/schemas/session.py`. New plans and evaluations use only these. The
evaluation schema requires one score per attached skill, or one to three
distinct scores when an older question has no recognized skills. A new plan
requires at least one question. Stored empty plans and plans or evaluations
with older skill names still load.

**Shared plumbing:** all Gemini calls go through `call_gemini()` in
`app/services/gemini_client.py` — never call
`client.models.generate_content()` elsewhere. Structured output passes the
assistant's Pydantic `response_model` directly as `response_schema`
(`response_mime_type="application/json"`) — no hand-written JSON-schema
tool definitions, unlike the old Anthropic tool-use approach. No manual prompt-
caching code — Vertex AI's implicit caching (on by default, ~90% discount
on repeated-prefix tokens above ~2048 tokens) covers what the old
`cache_control: ephemeral` breakpoint did, with no code required;
`usage_metadata.cached_content_token_count` is logged for visibility.

### AI time limits, retries and errors

Each call names a task. `app/services/ai_limits.py` gives each task a total
time limit (6 to 60 seconds) covering every attempt and wait. They apply per
task: one request that runs several tasks can take their sum. Scoring, planning
and reports also have a limit per attempt, so a stalled call leaves time to retry.

| Failure | Attempts | Then the caller gets | HTTP response |
|---|---|---|---|
| 429, 408, 500, 502, 503, 504 | up to 3, backoff with jitter | `APIError` | 502 |
| Network error | up to 3, backoff with jitter | `AIUnavailableError` | 502 |
| Output does not match the schema | 2, with a fixed message added | `AIOutputError` | 502 |
| Other API status (400, 403, 404...) | 1 | `APIError` | 502 |
| Google credentials | 1 | `GoogleAuthError` | 502 |
| Attempt limit reached, with time left | up to 3, backoff with jitter | `AITimeoutError` | 504 |
| Time limit reached | no more | `AITimeoutError` | 504 |
| Anything else | 1 | the exception | 500 |

A retry is skipped when less than 3 seconds would be left for it. Some routers
catch exceptions broadly and answer with their own status instead.

The SDK is pinned (`google-genai==2.8.0`) and told to make one attempt. Its
timeout covers each network read, not the whole call, so each attempt also runs
in a thread that is abandoned at the deadline.

### Saving and scoring answers

`app/api/sessions/`: `answers.py` holds the rules for saving answers and ending a
session, `follow_ups.py` chooses the next step and saves replies, `scoring.py` scores saved answers, and `service.py` creates sessions.

**Saving.** The browser sends the question index, the text and `base_version`, the
last version it saw (0 if none). One short transaction locks the session row, then
the answers:

| Situation | Result |
|---|---|
| Session is not in progress | 409 |
| Index out of range, or past the next question with nothing saved | 422 |
| Same text as saved | The saved answer (a retry) |
| Different text, and a follow-up was asked | 409 `answer_locked` |
| `base_version` matches | Saved, version goes up, old score cleared |
| `base_version` is out of date | 409 with the current answer |

Blank text is a skip. It follows the same rules.

**Follow-up questions.** After saving an answer, the browser asks for the next step
(`POST .../follow-up`). The interviewer suggests one and `interview_controller.py`,
plain code with no database or network, decides whether to ask one follow-up or move
directly to the next question. There is at most one follow-up per question and three per
interview, and none for a skipped, edited or already scored answer, an interview that has
ended, or a question the student has moved past. When none is allowed, no AI call is made.

The interviewer is called between two short transactions, and the second checks everything
again, so an edit, a finish or another request during the call is respected. A saved
follow-up is returned to every later request without an AI call. The interviewer has 6
seconds, with no retry after a temporary failure. Any failure moves the interview on (200,
logged as `interviewer_failed`).

A reply (`POST .../follow-up/reply`) is final. One with text raises `answer_version` and
clears any score. A blank one is a skip and leaves the version alone. An open follow-up
never blocks the next question, the finish or the report, and counts as skipped.

The answer and its reply are scored, reported on and quote-checked together, as two separate
texts: a quote must be inside one of them. Without a reply, the evaluator and the report
writer get exactly the text they would get if no follow-up had been asked.

**Scoring** happens after the exchange ends, in its own request, with no transaction open
during the AI call. `evaluation_status` is `not_needed` (blank), `pending`, `scored`
or `failed` (can be retried). A score is saved only if the answer's version is still
the one that was scored.

Who asks for the score depends on `SCORING_MODE`:

| | `direct` (default) | `queue` |
|---|---|---|
| When the interview moves on, or a follow-up is answered or skipped | The browser calls `/evaluate`, which scores it | The API adds a Cloud Task. `/evaluate` only returns the turn |
| When the interview finishes | Nothing | A report job is created in the same transaction, and every `pending` or `failed` answer is queued again |
| Temporary AI failure | Marked `failed` | Stays `pending`, and Cloud Tasks tries again |
| Gemini cap reached | The answer keeps its status, no report is saved, and the student gets a 503 to retry | Stays `pending`, and Cloud Tasks tries again |
| The report | `POST /api/reports/{id}` scores what is left and writes it | The worker writes it once the last answer has its score. `POST` returns 202 |

`queue` needs `SCORING_QUEUE`, `SCORING_WORKER_URL` and `SCORING_CALLER_ACCOUNT`; the
app does not start without them. The browser handles both a report and a 202.
`REPORT_QUEUE` is optional and gives reports a queue of their own. Set it on both the API and the worker.

Two settings are for load tests, and only the staging project accepts them: `FAKE_GEMINI` (made-up replies, saved
under the model name `simulated`) and `WORKER_EXIT_AFTER_CLAIM` (the worker dies mid-task).

**Scoring worker** (`app/worker.py`). The API's image, started as `app.worker:app`,
serves `POST /tasks/score`, `/tasks/score-attempt`, `/tasks/write-report`, `/tasks/sweep` and
`GET /health`. Cloud Run admits
only the accounts Cloud Tasks and Cloud Scheduler sign in as before our code runs, so the worker must stay private. An
original-answer task holds the session ID, question index and answer version. The worker
skips the AI call if the turn is gone, empty, scored or at
another version, or if the report is already saved. It tries once on a temporary failure
and leaves the retries to Cloud Tasks. A temporary failure (rate limit, provider down, time limit, database)
returns 503. A permanent one marks the answer `failed` and returns 200.

**Leases.** A worker claims an answer or revision for 60 seconds, or a report job for 120, before calling
Gemini. A second delivery gets a 503 while the claim is live, and only the current holder can
save. So there is one saved score per answer version and one saved report, but Gemini may be called
again if a worker dies before saving.

**Report jobs** (`app/api/reports/jobs.py`, table `report_jobs`) are `pending`, `ready` or `failed`. After
committing a score, the worker checks whether any answer is still waiting, and if not queues the report.
Saving a report locks the session, then its answers, and saves nothing if a score is no longer the
one the report was written from. Saving a score takes the same lock and is refused once a report exists.
Always lock the session before its answers.

**Sweep** (`app/api/reports/sweep.py`). Cloud Scheduler calls it every 2 minutes. It queues answers of finished
interviews, revisions and reports again if they have waited over 2 minutes with no live claim, at most 50 a run.
After 3 requeues it marks them `failed` and logs `sweep_gave_up`.

Tasks are added by `app/services/scoring_queue.py` after the change is committed, with
a 3-second limit. If that fails it is logged as `scoring_not_queued` and the answer stays
`pending`. `yns-api/scripts/load_test_scoring.py` measures the worker with a fake provider
on the local test database.

**Finishing** locks the answers, which can still be scored. Answering the last
question does not finish the interview. Finishing twice returns the same result.

**Reports** need a finished session and at least one answer. Answers with no score are tried first. Any
that still fail are listed in `unscored_turns`, which is saved with the report. If
none could be scored, no report is saved. A session keeps its first report.

**Where a score came from.** `evaluation_source` holds `prompt_version`, `model`
and `answer_version`. It describes the current evaluation only when that version
equals the turn's (an edit or a reply clears the evaluation but leaves this). A score that
includes a reply has `-follow-up` added to its prompt version. Rows scored
before migration 0005 have none.

**Answer revisions** (`app/api/attempts/`) belong to an original scored turn from a
completed interview. The feedback page lists them with `GET /api/sessions/{session_id}/attempts`.
`POST /api/sessions/{session_id}/turns/{turn_index}/attempts` saves one revision and starts
scoring. Sending the same cleaned text again returns the saved revision. `/attempts/score`
retries scoring. The worker receives just the revision ID. Revision writes go to
`interview_attempts`, so the original report and dashboard queries keep using the original turns.
Scoring claims the revision for up to 60 seconds before calling the evaluator. The claim
is saved before the call. An expired claim can be replaced, and only the current claim
holder can save the result.

The revision is scored as an answer to the main question. The comparison can show a numeric
skill difference when both answers used the same model and prompt version and the difference is
at least `ATTEMPT_SCORE_VARIATION` on the five-point scale. The setting stays unset until
the normal variation is measured. Feedback and grounded quotes are available without it.

**Fixed limits.** Each process makes at most `GEMINI_MAX_CONCURRENT` Gemini calls at once (default 20). A call waits up to
1 second for a place and is then refused with a 503 and code `ai_busy`. `app/services/rate_limits.py` counts job posting imports
(20 an hour) and resume uploads and parses (10 an hour) per student in `usage_counts`. Over the limit is a 429 with code
`rate_limited`. Both replies send `Retry-After`. During onboarding, a resume over the limit is saved but not analyzed.
The total across instances is in `infra.md`.

**Daily limit.** A student can start `DAILY_SESSION_LIMIT` interviews (default 10)
per day, counted from midnight US Central time; abandoned ones count. It is
checked before any AI call and again when saving, under a per-student advisory
lock that is never held during a call. Over it, `POST /sessions/` returns 429 with
code `daily_limit_reached`. A repeated `Idempotency-Key` returns its session.
Starts sent at the same moment may each pay for a plan, though only the allowed
number is saved. Failed starts don't count.

A turn's `created_at` is when the question was first answered (or skipped, until it
is answered). Activity counts use it, and edits don't move it.

### Request IDs and logs

`app/middleware/request_context.py` gives every request a new ID (a caller's
header is ignored), returns it as `X-Request-ID` and as `request_id` in error
bodies, and answers unhandled errors. Logs from `app.*` are one JSON object per
line (`app/log_config.py`), which replaces uvicorn's access log:

- `ai_attempt`: task, prompt version, model, duration, time since the call began,
  tokens, attempt number, result, whether it will retry, error type and status code.
- `session_created`, `session_request`: the session ID, so that a request's AI
  calls can be counted toward a session.
- `interviewer_failed`: the interviewer gave nothing usable, so the interview moved on.
- `scoring_postponed`, `scoring_failed`, `report_failed`: the worker's temporary and permanent failures.
- `lease_replaced`: a worker took over a claim that had run out, so Gemini may be paid twice.
- `sweep_gave_up`: the sweep stopped trying.
- `request`: method, route pattern, status, duration.

Logs never hold prompts, answers, resume text, emails, tokens or exception
messages. Exceptions appear as their types and code locations. Each prompt has a
`*_PROMPT_VERSION` constant beside it; change it when the prompt changes.

`yns-api/scripts/ai_baseline.py` reads these lines and prints p50 and p95 time and
tokens per task, and cost per session. It holds the prices and their date.

---

## API endpoints (FastAPI, all mounted under `/api` per `app/main.py`)

```
GET    /api/health
POST   /api/sessions/                 → create session + plan (optional Idempotency-Key header)
POST   /api/sessions/{id}/turns       → save an answer or a skip, no AI call
POST   /api/sessions/{id}/turns/{index}/follow-up         → one follow-up question, or move on
POST   /api/sessions/{id}/turns/{index}/follow-up/reply   → save a reply or a skip, no AI call
POST   /api/sessions/{id}/turns/{index}/evaluate   → score a saved answer (queue mode: only returns it)
POST   /api/sessions/{id}/finish      → finish, saving a last unsaved answer with it
PATCH  /api/sessions/{id}             → abandon an unfinished session, nothing else
POST   /api/resume/parse              → parse uploaded PDF into ResumeFacts
POST   /api/reports/{session_id}      → the saved report, or write it (finished sessions only). Queue mode: 202 until it is written
GET    /api/reports/{session_id}      → the saved report
GET    /api/reports/{session_id}/status → none, pending, ready or failed

GET    /api/sessions/?q=&type=&limit=&cursor=   → a page of the current user's completed sessions, newest first
GET    /api/sessions/unfinished       → newest session still in progress, or null
GET    /api/sessions/{id}             → session detail incl. plan and turns (history, resuming)
GET    /api/sessions/stats, /weekly-progress, /focus-area   → dashboard
GET/PUT /api/sessions/weekly-goal
POST   /api/sessions/{id}/transcriptions             → upload WAV audio (needs VOICE_BUCKET)
GET/DELETE /api/sessions/{id}/transcriptions/{job_id}

GET    /api/users, /api/users/{id}
POST   /api/onboarding/submit         → full onboarding write (Phase 3, was direct-to-Supabase)
GET    /api/career-profiles(/user/{id})
GET    /api/profile/purpose           → {"problem_to_solve": string | null}, the caller's own
PUT    /api/profile/purpose           → blank clears it; 404 if onboarding isn't done
GET    /api/job-postings/user/{id}
POST   /api/job-postings              → upsert current user's job posting (Phase 3)
GET    /api/resumes/user/{id}
POST   /api/resumes                   → resume re-upload widget (Phase 3)
GET    /api/user-skills/user/{id}
GET    /api/onboarding-summary/{user_id}

# Sign-up email verification (Phase 3 — Firebase has no built-in code flow)
POST   /api/auth/otp/start            → email a 6-digit code
POST   /api/auth/otp/verify           → verify code, create the Firebase user, return a custom token
GET    /api/auth/champion-access      → {"authorized": bool} for the caller's own token

# Champion portal — real backend, allowlist-gated (see docs/champion-dashboard.md)
GET    /api/champion/me
GET    /api/champion/students?search=&status=&range=&sortBy=&sortOrder=&page=&pageSize=
GET    /api/champion/students/{studentId}?range=
```

Auth (Phase 3): all authenticated routes require
`Authorization: Bearer <Firebase ID token>`, verified by `get_current_claims()`
(`app/middleware/auth.py`) via the Firebase Admin SDK's `verify_id_token(...,
check_revoked=True)` — `check_revoked=True` is deliberate, not the default,
so a disabled/revoked account is rejected immediately instead of up to an
hour later. Returns the token's `sub`/`uid` claim as `user_id`
(`app_users.id`, preserved from Supabase at import time). `/api/champion/*`
requires the same bearer token plus a **verified** email on the allowlist in
`app/admin_emails.py`, compared case- and whitespace-insensitively by
`is_admin_email()`. `is_champion()` in `app/dependencies.py` applies the check,
independent of the frontend guard below. It reads the token's own `email` and
`email_verified` claims, never the request or `user_metadata`. Role claims grant
no champion access.

**Frontend route protection (`yns-web/middleware.ts`):**
`PROTECTED_PREFIXES = ["/onboarding", "/dashboard", "/sessions", "/champion"]`
are gated (redirect to `/sign-in` if not signed in); `/champion` additionally
redirects to `/dashboard` when the `yns-role` cookie says `student`. That cookie
now records only what the API answered about the signed-in user
(`/api/auth/champion-access`), so it can rule champion access *out* but never
in — when it is absent, `components/champion/ChampionAccessGuard.tsx` asks the
API before the dashboard shell renders. What middleware itself sees is still
**unverified, a redirect hint only**, not a security boundary (real
server-side Firebase session verification needs `firebase-admin`, which
doesn't run on the Edge runtime `middleware.ts` uses). This was already true
before Phase 3 too (the comment predates the migration) — the API enforces
the same rule independently either way. `/history`, `/profile`, and
`/settings` are **still not** in that list — reachable by anyone with the
URL, logged in or not, though `/history`'s data calls still require a valid
bearer token server-side (so they 401 without a session). `/login` and
`/signup` redirect to `/sign-in` and `/sign-up` respectively (route naming
migrated).

---

## Interview + dashboard frontend

**Live path (this is the real UI):** `/practice` (mode picker) →
`/practice/session?mode=X` (`components/practice/PracticeSession.tsx`) →
on completion redirects to `/practice/session/{sessionId}/feedback`
(`components/practice/InterviewFeedbackPage.tsx`). Linked from the
dashboard via `components/dashboard/PracticeCards.tsx`.

Turn-by-turn, `PracticeSession` calls `submitAssistantTurn`.
`InterviewFeedbackPage` uses `hooks/use-interview-feedback.ts`, which loads the session
and its report. If there is no report yet, it asks for one, shows "Scoring in progress"
and reads the answers again every 4 seconds until that request returns. It fails after 3
minutes at most, with a retry. A reload or a later visit does the same.

**Dashboard** (`app/dashboard/page.tsx`): stats, weekly progress, weekly goal
and focus area come from `/api/sessions/stats`, `/weekly-progress`,
`/weekly-goal` (GET and PUT) and `/focus-area`. The focus area is the skill with the
lowest average over the last 12 completed sessions (at least two scores).
`/stats` and `/weekly-progress` take `?time_zone=` (IANA name, UTC if unknown)
for the streak and the chart, and `/weekly-goal` takes it for its week.

**Two API-calling conventions in active use, both authenticated:**
- `lib/utils/api-client.ts` — `apiFetch`, attaches `Authorization: Bearer
  <token>` via `getFirebaseIdToken()` (`lib/firebase/client.ts`). Used for
  onboarding-read/write and Champion endpoints.
- `lib/services/interview-assistant.ts` — `assistantFetch`, same
  `getFirebaseIdToken()` source, sends `Authorization: Bearer`. Used for
  `createAssistantSession`/`submitAssistantTurn`/`generateAssistantReport`.

**Dead/orphaned — do not build on these, they are unused:**
`app/sessions/[id]/page.tsx` and `app/sessions/[id]/report/page.tsx` (both
`return null`), all of `components/interview/*.tsx` (session-shell,
answer-input, question-card, turn-history, session-status-bar,
session-config-dialog), all of `components/report/*.tsx` (report-shell,
overall-score-card, category-breakdown, strengths/growth-areas/next-steps,
turn-review-accordion), and `app/actions/session.ts` (empty file). These are
an earlier design iteration superseded by the `/practice` flow above.

---

## Session history

`app/history/page.tsx` — the current user's completed sessions, 20 at a time with
a "Load more" button, a type filter and a search (type, date, answered/question
count, duration and average rating), each linking to `app/history/[sessionId]/page.tsx` →
`components/history/HistorySessionDetail.tsx` (session header + one
`HistoryQuestionCard` per turn + an `AssistantReportCard` generated via
`generateAssistantReport`). `hooks/use-interview-history.ts` loads the pages and
drops a reply that arrives after a newer search or filter has started.

Data comes from the API:
`getSessionHistory()`/`getSessionDetail(id)` in
`lib/services/interview-assistant.ts` call `GET /api/sessions/` and `GET
/api/sessions/{id}` with a Firebase bearer token.
`yns-api/app/api/sessions/router.py` (`list_sessions`, `get_session_detail`)
reads via SQLAlchemy/Cloud SQL (`app/api/sessions/history.py` for the list,
`get_turns_for_session` in `app/services/session_store.py`), with an
ownership check (`get_owned_session` in `sessions/service.py`) so one user can't fetch another's
session by id.

**The list's pages and search.** `GET /api/sessions/` takes `limit` (20, at most 50),
`cursor`, `type` and `q`, and returns `sessions` and `next_cursor` (null on the last
page). Pages continue after the last `(created_at, id)` seen, never by offset, using
a partial index on completed sessions. The cursor grants nothing: every query
filters by the signed-in student. `type` matches the type the list shows. Search runs
in SQL, ignoring case, over the plan, questions, answers and, for answers that aren't
blank, the latest follow-up and the evaluation's notes. Each field is matched on its
own. A search with no match reads all of that student's interviews.

`app/sessions/[id]/page.tsx` and `app/sessions/[id]/report/page.tsx` are
still the dead stubs (`return null`) from the earlier design iteration —
session history lives at `/history`, not `/sessions/[id]`.

---

## Champion Dashboard (mentor/admin)

Full detail lives in **`docs/champion-dashboard.md`** — read that before
touching anything under `app/champion/`, `app/api/champion/`, or
`lib/champion/`. Summary:

One real page, `/champion/dashboard` — every authorized champion sees the
same organization-wide student roster (search, activity filter, date range,
sort, pagination), with a read-only details drawer per student. Champions
are **not** assigned individual students; there's no per-mentor scoping.
`app/champion/page.tsx` and `app/champion/students/page.tsx` are thin
redirects into `/champion/dashboard`, kept only so old links/sidebar entries
resolve.

**Real backend, real auth, no mock data on either side.** All numbers are
aggregated in Postgres via `app/api/champion/service.py` (SQLAlchemy over
`DATABASE_URL`, no RLS on Cloud SQL at all — this endpoint needs a
cross-student aggregate, so `require_champion_user` is the only thing
gating it, by design). Gated in three places, only the last of which is a
security boundary: `yns-web/middleware.ts` (unverified redirect hint, see
Frontend route protection above), `components/champion/ChampionAccessGuard.tsx`
(asks `/api/auth/champion-access` before rendering the shell, and sends
non-champions to `/dashboard`), and `require_champion_user` in
`yns-api/app/dependencies.py` (401/403 on every `/api/champion/*` route — the
backend does not trust either frontend gate).

Champion access is an **email allowlist**, `ADMIN_EMAILS` in
`yns-api/app/admin_emails.py` — not a database column, not a role claim. The
account's email must also be verified. Add
an address there and redeploy the API to grant it; delete the line to revoke it
(checked per request, so it takes effect immediately, unlike the custom claims
this replaced). Comparison is case- and whitespace-insensitive.

Being on the list **adds** the champion experience rather than replacing the
student one: the same account can use either dashboard, and which one it enters
is whatever the user picked on the login page (see Auth below). Nothing about
the choice is persisted.

Known schema gaps (documented, not bugs — see champion-dashboard.md for the
fixes): `school` and `phone` aren't stored anywhere so the drawer shows
"Not provided"; practice time is derived from session wall-clock span, not
a stored duration.

---

## Auth / profile / settings

- Routes: `app/(auth)/sign-in/page.tsx`, `app/(auth)/sign-up/page.tsx`,
  both wrapping `components/auth/AuthFormCard.tsx` inside
  `components/auth/AuthPageFrame.tsx`. `/login` and `/signup` are old paths
  that now just redirect (via `middleware.ts`) to `/sign-in`/`/sign-up`.
- `AuthFormCard.tsx` does **email + password only**
  (`signInWithEmailAndPassword`) — no magic link, no Google SSO. Sign-in offers
  a Student/Champion segmented control (`components/auth/LoginModeSelector.tsx`,
  defaulting to Student) that shares one form: the mode only decides where the
  user lands afterwards, via `getPostLoginRedirect(uid, mode)` in
  `lib/services/auth.ts`. Student keeps the old behaviour (onboarding when
  `onboarding_completed` is false, otherwise `/dashboard`); Champion calls
  `/api/auth/champion-access` and either goes to `/champion/dashboard` or, if
  the API says no, stays put with "This account does not have Champion access."
  plus a *Continue as Student* button — no sign-out, since they are already
  authenticated and may just have picked the wrong mode. Sign-up has no mode
  selector; it always creates a plain student account. Sign-up is
  a custom two-step OTP flow (Phase 3 — Firebase has no built-in "type a
  code" verification): `POST /api/auth/otp/start` emails a 6-digit code via
  Resend, then `POST /api/auth/otp/verify` checks it, creates the Firebase
  user server-side (`email_verified=True`), and returns a custom token the
  client signs in with via `signInWithCustomToken`. With `OTP_BYPASS` on (allowed
  only in the staging project) no code is sent or checked, except for a
  Champion-listed email, and the account is created with `email_verified=False`.
  Limits per email, listed or not: a new code at most every 30 seconds, at most
  10 codes in any 24 hours, and 5 guesses per code. Only the newest code works,
  and a successful sign-up deletes them all. `app/auth/callback/route.ts`
  (the old Supabase PKCE callback route) was deleted — it was already dead
  code before Phase 3 (sign-up used `verifyOtp`, not a redirect) and had no
  Firebase equivalent need.
- `app/settings/page.tsx` → `components/settings/SettingsPage.tsx`:
  account info + password update (`updatePassword(user, newPassword)`,
  min 6 chars, confirm-match validation — surfaces a clear message on
  Firebase's `auth/requires-recent-login` rather than building a full
  reauth flow) + other settings rows.
- `app/profile/page.tsx` uses `components/profile/ProfileSummaryCard.tsx`,
  `components/profile/NextStep.tsx` (resume re-upload), and
  `components/profile/ResumeCard.tsx`.
