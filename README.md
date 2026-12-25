# Your Next Steps · Interview Practice

**What problem do you want to solve?**

That question anchors the interview practice platform built for Your Next Steps, a nonprofit serving high school students, college students, and recent graduates.

[Student experience](#student-experience) · [Mentor dashboard](#mentor-dashboard) · [Architecture](#architecture) · [Google Cloud](#google-cloud-infrastructure) · [Terraform](#terraform-and-capacity-planning) · [Try the demo](#try-the-demo) · [Local development](#local-development)

## Why YNS

A student preparing for a first interview may have plenty to talk about and little experience explaining why it matters. A school project, a shift at work, or a volunteer role can reveal how they solve problems. The hard part is turning that experience into a specific answer.

YNS gives students a place to practice that skill before a real interview. Feedback focuses on **specificity, self-awareness, and alignment with the opportunity**. Accent, filler words, eye contact, and speaking style are outside the rubric.

> **Example answer**<br>
> “Our tutoring club had a long waitlist, so we changed how we scheduled sessions.”
>
> **Follow-up**<br>
> “What part of the scheduling change did you personally work on?”
>
> **Example coaching**<br>
> “You named the problem clearly. When you say ‘we changed how we scheduled sessions,’ I can’t yet tell what you contributed. Walk me through one decision you made and how it affected students on the waitlist.”

## Student experience

| Stage | What students can do |
| --- | --- |
| Set a goal | Choose the high school or career track, describe a problem they care about, and add interests, skills, or a résumé. |
| Prepare for an opportunity | Choose behavioral, technical, résumé-based, job-posting, or mixed practice. For a target job, review a company brief with links to supporting sources when available. |
| Practice | Type or dictate answers. A follow-up can ask for a concrete example or steer the conversation back to the question. |
| Review feedback | See skill scores, strengths, and growth areas alongside excerpts from their answers. The session report suggests three concrete next steps. |
| Try again | Revisit a question in history, write a new answer, and compare attempts while keeping the original interview intact. |
| Build a habit | Set a weekly goal, track a practice streak, and see which growth theme comes up most often across reports. |

## Mentor dashboard

YNS calls its mentors **Champions**. The [Champion dashboard](yns-platform/docs/champion-dashboard.md) gives authorized mentors a read-only view of student activity across the organization. They can search and filter the roster, then open a student’s practice history to prepare for a check-in.

## Architecture

The [Next.js web app](yns-platform/yns-web/) handles the practice experience. The [FastAPI service](yns-platform/yns-api/) owns interview state, data access, and model calls.

```mermaid
flowchart LR
    Web[Next.js · TypeScript] -->|Sign in| Auth[Firebase Auth]
    Web -->|Firebase ID token| API[FastAPI · Python]
    API -->|Profiles, answers, reports| DB[(PostgreSQL · Cloud SQL)]
    API -->|Planning, follow-ups, scoring| AI[Gemini · Vertex AI]
```

### Multi-agent orchestration

Four [specialized agents](yns-platform/yns-api/app/core/assistants/) use Gemini on Vertex AI. Each returns a typed Pydantic response. FastAPI controls the interview lifecycle, with PostgreSQL holding the shared state between calls.

| Agent | Responsibility | Application control |
| --- | --- | --- |
| Planner | Build a personalized question sequence from the student’s goals, résumé, and target role. | Each question carries the skills the evaluator will assess. |
| Interviewer | Decide whether a more specific example would help. | The [controller](yns-platform/yns-api/app/core/interview_controller.py) permits one follow-up per question and three per session. A six-second timeout advances the interview. |
| Evaluator | Score the answer and any follow-up reply against the question’s rubric. | The API accepts a score only for the answer version the evaluator saw. |
| Reporter | Synthesize patterns across the interview and recommend what to practice next. | A [quote checker](yns-platform/yns-api/app/core/assistants/quotes.py) removes unsupported excerpts from structured feedback. Each quote must appear within a single answer or reply. |

**Company research** runs independently of interview creation. A [LangGraph workflow](yns-platform/yns-api/app/services/company_research/service.py) chooses when to search the web, read a page, or validate the evidence behind a claim. The API limits research to four concurrent jobs per process and caches results for an hour. Students can start practicing while the brief is still being assembled.

### Concurrency and consistency

A student can double-click Submit, edit an answer in another tab, or finish the interview while Gemini is still responding. The [session service](yns-platform/yns-api/app/api/sessions/) handles each race at the database boundary.

| Failure scenario | How the system responds |
| --- | --- |
| The browser retries after losing a response. | A short transaction locks the session row. Identical submissions return the existing answer without incrementing its version. |
| Two tabs submit different edits. | Optimistic concurrency control checks `base_version`. A stale write returns HTTP 409 with the current answer. |
| The interview ends during a model call. | The API releases database locks before calling Gemini and rechecks session state before saving a follow-up. |
| A scoring task arrives twice or finishes late. | The worker skips obsolete tasks. A conditional write keeps the first score saved for the current answer version. |

### Retry policy and observability

The [Gemini client](yns-platform/yns-api/app/services/gemini_client.py) gives each task a deadline and disables automatic SDK retries. It allows up to three attempts in total, using **exponential backoff with jitter** for transient failures and one immediate retry for invalid structured output. It skips a retry if the remaining time budget is too short.

The interviewer prioritizes response time and moves on after a temporary failure. Queued scoring can wait, so the worker returns HTTP 503 and lets Cloud Tasks schedule the retry. This prevents retries from multiplying across the SDK, application, and queue.

Request IDs connect API activity to model attempts. Logs capture prompt versions, latency, token usage, and retry decisions without recording student answers. The [evaluation suite](yns-platform/yns-api/evals/) separately tests agreement with human ratings and sensitivity to changes in writing style.

## Google Cloud infrastructure

Scoring supports two execution modes. **Direct mode** is the default and runs evaluation in a separate API request. **Queue mode** moves scoring to an independently scalable Cloud Run worker. The worker and [Terraform configuration](yns-platform/infra/) are implemented locally and await deployment.

```mermaid
flowchart LR
    API[FastAPI on Cloud Run] -->|Commit answer| DB[(Cloud SQL)]
    API -->|Enqueue versioned task| Q[Cloud Tasks]
    Q -->|Authenticated HTTP| W[Cloud Run worker]
    W -->|Read answer and save score| DB
    W -->|Evaluate| V[Vertex AI]
    M[Cloud Monitoring] -.-> Q
    M -.-> W
```

### Terraform and capacity planning

Why cap the queue at **10 concurrent tasks**? In a [local load test](yns-platform/docs/infra.md#limits-and-timeouts), doubling concurrency from 10 to 20 nearly doubled throughput but exhausted the worker’s 15-connection PostgreSQL pool.

| Concurrent tasks | Answers scored per second | Peak database connections |
| ---: | ---: | ---: |
| 5 | 2.4 | 5 |
| 10 | 4.8 | 7 |
| 20 | 9.4 | 15 |

The test used one local worker and a simulated AI provider with two-second latency and a 5% failure rate. These measurements inform database sizing. Live Vertex AI throughput still needs verification.

The [Terraform defaults](yns-platform/infra/variables.tf) limit Cloud Tasks to five dispatches per second and ten in flight, leaving database headroom. A [Terraform precondition](yns-platform/infra/worker.tf) rejects queue concurrency above the fleet’s configured capacity (maximum instances × requests per instance).

[Terraform tests](yns-platform/infra/tests/rules.tftest.hcl) use a mocked Google provider to check that Cloud Run enforces IAM, Cloud Tasks signs requests as the intended caller, and infrastructure updates preserve the worker image deployed by the release process.

### Operations and access control

- **Recovery.** Finishing an interview requeues pending and failed evaluations. Report generation waits up to 15 seconds for pending work in queue mode, then scores remaining answers directly.
- **Least privilege.** The API enqueues tasks, a dedicated caller identity invokes the worker, and the worker uses its own runtime identity to access Vertex AI and the database secret. [IAM grants](yns-platform/infra/iam.tf) define those boundaries.
- **Monitoring.** [Cloud Monitoring policies](yns-platform/infra/alerts.tf) cover worker failures and a queue that stops draining.

Student access is enforced separately. [FastAPI dependencies](yns-platform/yns-api/app/dependencies.py) verify Firebase identity and role requirements. Student routes check resource ownership, and Champion access requires server-side authorization.

Explore the [architecture reference](yns-platform/docs/architecture.md) and [infrastructure guide](yns-platform/docs/infra.md) for implementation details.

## Try the demo

Run a full interview on your own machine, from sign-in to report. You need [Docker](https://docs.docker.com/get-docker/) Engine 28 or later, and no accounts, keys or `.env` file. It costs nothing. (Older engines can expose the demo's ports to your local network, even though it publishes them on this machine only.)

```bash
cd yns-platform
docker compose -f docker-compose.demo.yml up --build
```

Once the images are built, it can run with the internet off:

```bash
docker compose -f docker-compose.demo.yml up --no-build --pull never
```

Open [localhost:3000](http://localhost:3000). The password is `demo-password` for every account.

| Account | What to try |
| --- | --- |
| `new.student@example.com` | Onboarding and a first interview. Give one vague answer to get a follow-up. |
| `practiced.student@example.com` | Four past interviews, their feedback, and retrying an answer. |
| `champion@example.com` | The mentor dashboard. Choose **Champion** on the sign-in page. |

**What is real:** the web app, API, scoring worker, database migrations, permission checks, retries, and the check that every quote is in the student's answer.

**What is simulated:** no AI model runs. Fixed rules write the plans, follow-ups and feedback, so every page says "Demo: simulated AI feedback". The one exception is the five-question interview from four days ago: its answers are made up, but [Gemini wrote its feedback](yns-platform/yns-api/demo/record.py), which was saved in advance and is labelled as recorded. The [Firebase Auth emulator](https://firebase.google.com/docs/emulator-suite/connect_auth) handles sign-in, and a [small stand-in](yns-platform/yns-api/demo/queue.py) replaces Cloud Tasks and Cloud Scheduler. Sign-up, voice, company research, reading a résumé and importing a posting from a link are off. You can type answers and paste a posting.

With the demo running, use a second terminal in `yns-platform`:

```bash
# Check sign-in, permissions and a whole interview through the API
docker compose -f docker-compose.demo.yml exec demo-api python -m demo.check
# Follow a report through the worker, the database and the simulated AI
docker compose -f docker-compose.demo.yml exec demo-api python -m demo.traces --route write-report
# Kill the worker while a report is being written. The report still arrives, in about three minutes
docker compose -f docker-compose.demo.yml restart -t 0 demo-worker
# Load test: 10, then 30 students finishing together, on a database of its own
docker compose -f docker-compose.demo.yml run --rm load-test
```

The load test saves its results in `yns-platform/.local-logs/load-test/`. Compare them with the [recorded benchmarks](yns-platform/docs/benchmarks/after-queue.md).

To stop everything and delete its data:

```bash
docker compose -f docker-compose.demo.yml --profile load-test down -v
```

## Local development

Student access and deployment are paused. This README describes the features in the repository.

Follow the [one-time setup](yns-platform/docs/local-development.md#one-time-setup) for Python 3.11, Node.js 20, Docker, dependencies, environment files, and Google credentials. Local development uses PostgreSQL in Docker. Firebase and Gemini still require cloud credentials.

From the repository root, start the database, migrations, and API in one terminal.

```bash
cd yns-platform
./scripts/dev-api.sh
```

Start the web app in a second terminal, then open [localhost:3000](http://localhost:3000).

```bash
cd yns-platform/yns-web
npm run dev
```

### Checks

Run the [local check script](yns-platform/scripts/check.sh) from the repository root with Docker running.

```bash
cd yns-platform
docker compose -f docker-compose.test.yml up -d --wait
bash scripts/check.sh
```

The script reports skipped database tests separately. Runs against live Gemini incur charges. See the [evaluation guide](yns-platform/yns-api/evals/README.md) before running them.
