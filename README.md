![Your Next Steps · AI interview coaching · What problem do you want to solve?](yns-platform/docs/readme/banner.svg)

<p align="center">
  <a href="#technology-stack">Stack</a> ·
  <a href="#try-the-demo">Demo</a> ·
  <a href="#multi-agent-orchestration">AI agents</a> ·
  <a href="#ai-evaluation">Evaluation</a> ·
  <a href="#distributed-systems-on-google-cloud">Architecture</a> ·
  <a href="#google-cloud">Google Cloud</a> ·
  <a href="#infrastructure-as-code-with-terraform">Terraform</a> ·
  <a href="#performance">Performance</a> ·
  <a href="#development">Development</a>
</p>

Built for the nonprofit **Your Next Steps**, YNS helps high school students, college students, and recent graduates practice interviews. Students can tailor questions to a résumé or job posting, answer by voice or text, and compare revisions against feedback that quotes their own words.

## Technology stack

| Layer | Technologies | Role |
| --- | --- | --- |
| Student experience | **Next.js · React · TypeScript · Tailwind CSS** | Voice and text practice, draft recovery, and side-by-side retries |
| AI orchestration | **Gemini on Vertex AI · LangGraph · Pydantic** | Adaptive interviews, evidence verification, and structured scoring |
| API and data | **Python · FastAPI · Firebase Auth · SQLAlchemy · PostgreSQL** | Identity, access control, and versioned interview state |
| Google Cloud | **Cloud Run · Cloud Tasks · Cloud SQL · Cloud Scheduler** | Independent scaling for interactive requests and background jobs |
| Infrastructure and observability | **Terraform · Docker · OpenTelemetry · Cloud Monitoring** | Reproducible environments, distributed tracing, and alerts |

## From a broad answer to a specific story

> **Student**　“I want to help people in my community get the support they need, because everyone deserves a fair chance.”
>
> **Interviewer**　“Who is one person you've seen run into this?”
>
> **Student**　“My neighbor. She lost food benefits for six months because she left one box blank, and nobody told her which box it was.”
>
> **Coach**　“Next time, connect your opening statement about community support directly to the specific benefits process you want to fix.”

From the [recorded demo interview](yns-platform/yns-api/demo/recorded_interview.json) with fictional answers and Gemini feedback. The rubric scores specificity, self-awareness, and alignment. Accent, filler words, and speaking style are outside the rubric.

Students can [dictate an answer](yns-platform/yns-web/hooks/use-push-to-talk-transcription.ts) with Google Cloud Speech-to-Text, edit the transcript, and retry the same question later. The original answer stays in History. Mentors use the [Champion dashboard](yns-platform/docs/champion-dashboard.md) to review practice patterns before a check-in.

## Try the demo

With Docker Engine 28+ and Compose, run the full interview without cloud credentials.

```bash
cd yns-platform
docker compose -f docker-compose.demo.yml up --build
```

Open [localhost:3000](http://localhost:3000) with **`practiced.student@example.com`** and **`demo-password`**. In **History**, open the recorded interview above, retry a question, and compare both attempts side by side.

<details>
<summary>More accounts and demo behavior</summary>

Use the same password with `new.student@example.com` for onboarding or choose **Champion** and sign in as `champion@example.com` to explore the [mentor dashboard](yns-platform/docs/champion-dashboard.md).

The demo runs the API, PostgreSQL, and scoring worker with emulated sign-in and task delivery. New feedback uses fixed rules. Voice, company research, sign-up, résumé parsing, and URL imports are disabled. You can paste a job description.

</details>

## Multi-agent orchestration

### Adaptive interviews with Gemini

Four [specialized agents](yns-platform/yns-api/app/core/assistants/) carry a shared rubric through the interview. Here’s how their responsibilities fit together in the example above.

| Agent | Responsibility | In the practice interview |
| --- | --- | --- |
| **Planner** | Pair each question with the skills it should reveal. | Ask who experiences the problem to assess specificity and motivation. |
| **Interviewer** | Decide when a follow-up would help. | Ask the student to name one person behind “my community.” |
| **Evaluator** | Score the answer and follow-up together. | Cite the six-month loss of benefits as evidence of specificity. |
| **Reporter** | Find patterns across the session and recommend three next steps. | Help the student bring the concrete example into their opening answer. |

The [Python controller](yns-platform/yns-api/app/core/interview_controller.py) allows one follow-up per question and three per interview. A [six-second deadline](yns-platform/yns-api/app/services/ai_limits.py) keeps students moving when a model call stalls.

### Company research with LangChain’s LangGraph

A student can start practicing for a role while a [LangGraph workflow](yns-platform/yns-api/app/services/company_research/service.py) researches the employer. The agent chooses when to search, read another page, or submit evidence for a company brief.

Every excerpt must appear verbatim on its cited page. A separate Gemini verifier checks the evidence against the target company and role. Unsupported claims are withheld. Each run has a [budget](yns-platform/yns-api/app/services/company_research/models.py) of four page reads, seven model calls, and 32 seconds. The [API caches results](yns-platform/yns-api/app/api/company_research/service.py) for an hour.

## AI evaluation

**Can students find the evidence?** Pydantic validates the response structure. A [quote checker](yns-platform/yns-api/app/core/assistants/quotes.py) then checks each excerpt against a single answer or reply. It accepts differences in capitalization and spacing but rejects a quote pieced together across two turns.

**Does phrasing change the score?** The [evaluation suite](yns-platform/yns-api/evals/README.md) includes 40 answers split into tuning and holdout sets, plus 16 pairs that vary writing style while preserving meaning. These pairs test whether filler words or stylistic changes affect the same underlying answer.

**When is a model upgrade worth it?** The [comparison tool](yns-platform/yns-api/evals/compare.py) weighs agreement with human ratings against p95 latency and cost per 100 answers. It [bootstraps whole answers](yns-platform/yns-api/evals/metrics.py) to keep repeated generations together. If a candidate fails to score an answer the baseline handled, the comparison is inconclusive.

## Distributed systems on Google Cloud

Students can move to the next question while a Cloud Run worker scores the previous answer. PostgreSQL records what still needs to happen, so closing the browser after finishing doesn’t interrupt report generation.

```mermaid
flowchart LR
    Web[Next.js] -->|Firebase ID token| API[FastAPI]
    API -->|Save answer| DB[(Cloud SQL)]
    API -->|Versioned job| Q[Cloud Tasks]
    Q --> W[Cloud Run worker]
    W -->|Save feedback| DB
    API -->|Interview| AI[Gemini on Vertex AI]
    W -->|Evaluate| AI
    S[Cloud Scheduler] -.->|Recover jobs| W
```

### Keeping student work safe

**Two tabs edit the same answer.** [Browser drafts](yns-platform/yns-web/lib/answer-drafts.ts) remember the saved version they started from. A short [transaction](yns-platform/yns-api/app/api/sessions/answers.py) locks the session row. Identical retries return the existing answer, while a stale edit receives HTTP 409 and the current answer.

**A score arrives after an edit.** The [scorer](yns-platform/yns-api/app/api/sessions/scoring.py) calls Gemini outside the database transaction. It writes feedback only if the version still matches, so a delayed response cannot replace a newer score.

**A worker crashes.** Finishing an interview and creating its [report job](yns-platform/yns-api/app/api/reports/jobs.py) happen in one transaction. A second worker can take over when the first worker’s lease expires. A [scheduled sweep](yns-platform/yns-api/app/api/reports/sweep.py) uses PostgreSQL `SKIP LOCKED` so concurrent recovery runs can share the work.

## Google Cloud

### Horizontal scaling on Cloud Run

In a [classroom load test](yns-platform/docs/benchmarks/staging/results-session-a.md), 90 students finishing within ten seconds generated 540 evaluations and 90 reports. Scaling from one to four workers cut the median report wait from **166 to 42 seconds** while median answer saves stayed near 100 ms.

The API had a different bottleneck. Each instance could plan 20 interviews at once. With Cloud Run configured for 80 concurrent requests, excess starts failed so quickly that the autoscaler saw little demand. [Matching concurrency to 20](yns-platform/docs/benchmarks/staging/results-session-b.md) let the fleet grow to six to nine active instances and sustain **20 starts per second** across three runs.

### Capacity planning for classrooms

The [capacity model](yns-platform/docs/benchmarks/staging/capacity-model.md) estimates report wait times for classes of **30, 100, and 300 students**. It accounts for unfinished scoring work and how quickly Cloud Tasks resumes dispatching after an idle period. For the first class of the day, queue startup can limit throughput even when workers are available.

The model also sets a Cloud SQL connection budget. At six connections per instance, ten API instances and four workers need **84 database connections** at peak scale.

### Distributed tracing with OpenTelemetry

[OpenTelemetry](yns-platform/yns-api/app/tracing.py) follows a request from FastAPI through [Cloud Tasks](yns-platform/yns-api/app/services/scoring_queue.py) to the worker. Engineers can separate queue delays from database queries and Gemini inference time. An allowlist keeps student text out of exported traces.

The [Gemini client](yns-platform/yns-api/app/services/gemini_client.py) tracks token usage and enforces a deadline for each task. It disables automatic SDK retries so the application and queue can coordinate retries without multiplying model calls.

## Infrastructure as code with Terraform

[Terraform provisioned 31 Google Cloud resources](yns-platform/docs/infra.md) for the scoring system’s staging rollout. The configuration ties the number of jobs Cloud Tasks can dispatch to the number of requests the worker fleet can serve.

| Design decision | What Terraform enforces |
| --- | --- |
| **Limit concurrent work** | A [plan-time check](yns-platform/infra/worker.tf) rejects queue concurrency above fleet capacity. Four workers handling ten requests each give scoring and reporting a shared budget of 40 tasks in flight. |
| **Separate permissions** | [IAM bindings](yns-platform/infra/iam.tf) separate the caller from the worker that runs inference. The worker’s secret access is scoped to the database URL. |
| **Recover missing jobs** | [Cloud Scheduler](yns-platform/infra/scheduler.tf) defines a sweep every two minutes and authenticates requests to the private worker with an OIDC token. |
| **Detect delayed feedback** | [Cloud Monitoring](yns-platform/infra/alerts.tf) alerts on repeated worker failures, a queue that stays nonempty for 15 minutes, or a recovery sweep that exhausts its attempts. |

The [Terraform test suite](yns-platform/infra/tests/rules.tftest.hcl) covers **16 scenarios**, including whether worker timeouts fit within job leases and infrastructure updates preserve the container image deployed by the release pipeline.

## Performance

| Benchmark | Result | What changed |
| --- | --- | --- |
| [Student history](yns-platform/docs/benchmarks/15b-after.md#stress) | **4.29 s → 95 ms** p95 | PostgreSQL search and keyset pagination |
| [Worker throughput](yns-platform/docs/benchmarks/staging/results-session-a.md) | **214 → 835 tasks/min** | One to four Cloud Run workers |
| [Interview starts](yns-platform/docs/benchmarks/staging/results-session-b.md) | **14,400 accepted · 0 refused** | Cloud Run concurrency matched to model capacity |
| [Failure recovery](yns-platform/docs/benchmarks/staging/results-drill.md) | **90/90 jobs recovered** | Expiring leases and scheduled retries |

### Faster history as students practice

Opening History once loaded every interview and answer into Python. The [new query](yns-platform/yns-api/app/api/sessions/history.py) searches in PostgreSQL, pages by `(created_at, id)`, and loads answers only for the visible sessions. For a student with 500 interviews, first-page p95 latency fell **97.8%**. A deep page took 94 ms, within a millisecond of the first.

### Recovery after failure

The [recovery drills](yns-platform/docs/benchmarks/staging/results-drill.md) interrupted workers during 50 jobs and discarded 40 queued tasks. All 90 completed without manual repair. Across five database restarts, all 53 waiting reports also recovered.

<details>
<summary>Benchmark conditions and trade-offs</summary>

The [history baseline](yns-platform/docs/benchmarks/15b-before.md#stress) and optimized service handled 20 concurrent requests against 50,450 interviews. Timings include JSON serialization and exclude HTTP. Cloud tests simulated Gemini responses to isolate infrastructure performance.

Recovery took longer than the page’s five-minute timeout for all 25 interrupted report jobs. Students could retrieve those reports later in History.

</details>

## Development

[Setup guide](yns-platform/docs/local-development.md) · [Architecture](yns-platform/docs/architecture.md) · [Capacity model](yns-platform/docs/benchmarks/staging/capacity-model.md) · [Evaluation guide](yns-platform/yns-api/evals/README.md)

<details>
<summary>Trace a report, run a load test, or check the codebase</summary>

From `yns-platform/` with the demo running, use a second terminal.

```bash
docker compose -f docker-compose.demo.yml exec demo-api python -m demo.check
docker compose -f docker-compose.demo.yml exec demo-api python -m demo.traces --route write-report
docker compose -f docker-compose.demo.yml run --rm load-test
docker compose -f docker-compose.demo.yml --profile load-test down
```

After [development setup](yns-platform/docs/local-development.md#one-time-setup), run the API and web checks from `yns-platform/`.

```bash
docker compose -f docker-compose.test.yml up -d --wait
bash scripts/check.sh
```

</details>
