# Your Next Steps · Interview Practice

**What problem do you want to solve?**

That question anchors the interview practice platform built for Your Next Steps, a nonprofit serving high school students, college students, and recent graduates.

[Student experience](#student-experience) · [Mentor dashboard](#mentor-dashboard) · [Architecture](#architecture) · [Local development](#local-development)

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

### What happens when a student submits an answer?

1. **Save the answer first.** The [session API](yns-platform/yns-api/app/api/sessions/) locks the session row in a short PostgreSQL transaction. Repeating the same submission returns the saved answer. If another tab has already changed it, a stale edit receives an HTTP 409 with the current answer.
2. **Decide whether to dig deeper.** Gemini can suggest a follow-up. The [interview controller](yns-platform/yns-api/app/core/interview_controller.py) checks the saved state and allows at most one follow-up per question and three per interview. If the model times out, the student can move on.
3. **Score the exchange.** Once the exchange ends, the evaluator scores the skills attached to the question. Answer versions keep a late scoring result from replacing feedback for a newer edit.
4. **Check the evidence.** Pydantic validates the structure of model responses. A separate [quote checker](yns-platform/yns-api/app/core/assistants/quotes.py) compares each structured excerpt with the corresponding answer and removes unsupported quotes before saving feedback.

### Access and reliability

- **Authorization** lives in the API. [FastAPI dependencies](yns-platform/yns-api/app/dependencies.py) verify Firebase identity and role requirements. Student routes check resource ownership, and Champion access requires a separate server-side check.
- **Model calls** go through a [shared Gemini client](yns-platform/yns-api/app/services/gemini_client.py) with time limits, bounded retries, and request logging. This gives developers a way to investigate latency and cost without logging student answers.
- **Feedback quality** has its own [evaluation suite](yns-platform/yns-api/evals/). It compares model scores with human ratings and tests whether changes in writing style affect scores for equivalent answers.

See the [architecture reference](yns-platform/docs/architecture.md) for the data model, endpoints, and interview lifecycle.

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
