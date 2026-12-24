# YNS Product and Engineering Roadmap

**Date:** 24 December 2026 · **Code reviewed:** commit `1cb8907` · **Status:** proposal, nothing implemented

## Contents

1. [Summary](#1-summary)
2. [Goals and constraints](#2-goals-and-constraints)
3. [Current state](#3-current-state)
4. [Fix before reopening](#4-fix-before-reopening)
5. [Flagship features](#5-flagship-features)
6. [Supporting features](#6-supporting-features)
7. [Frontend overhaul](#7-frontend-overhaul)
8. [Infrastructure and operations](#8-infrastructure-and-operations)
9. [Later and cut](#9-later-and-cut)
10. [What to avoid](#10-what-to-avoid)
11. [Delivery plan](#11-delivery-plan)
12. [Measuring success](#12-measuring-success)
13. [Portfolio value](#13-portfolio-value)
14. [Open decisions](#14-open-decisions)
15. [Appendix: deferred designs](#15-appendix-deferred-designs)

---

## 1. Summary

YNS already has a distinctive idea: help students give specific, honest answers, built around the question *"What problem do you want to solve?"* The prompts and schemas express that idea well. Much of it never reaches the student.

The roadmap therefore finishes the core promise first. Scope is deliberately small: three core builds, the infrastructure they need, and a retry feature. Job-posting features and two small experiments follow only once that core is proven.

| | Build | What the student gets | What it demonstrates |
|---|---|---|---|
| **F3** | Reliable sessions | No lost answers, and interviews that resume | Software engineering, infrastructure |
| **F1** | Adaptive interview orchestration | Follow-up questions, and no invented quotes | AI engineering |
| **F2** | Evaluator v2 | Fairer, more specific feedback | AI evaluation |
| **F4** | Retry and compare | A way to act on the feedback | Full stack |
| **F5** *(after the core)* | Requirement map and saved postings | "What should I practice for *this* job?" | Structured extraction, evidence linking |
| **F6** *(add-on)* | Interview prep agent | A cited company brief | Tool-using agents |

Security fixes and the first style-bias test come before all of these. [Section 9](#9-later-and-cut) lists what was left out and why, and the [appendix](#15-appendix-deferred-designs) keeps those designs.

## 2. Goals and constraints

| Topic | Decision |
|---|---|
| Status | The project is on hold for students, so larger changes are safe to make now |
| Audience | High school students, college students and recent graduates have equal priority |
| Outcomes | Better practice, better answers, better interview outcomes |
| Career value | Work should show real depth in software engineering, AI/ML and infrastructure |
| Champions | Not involved today, but could be for a feature that justifies it |
| Budget | Reasonable limits, with no fixed figure |
| Frontend | A significant improvement is planned, starting with the interview room and feedback page |
| Target role | Undecided, so scope favors work that counts for software, AI and infrastructure roles |
| Way of working | One owner running several coding agents for a week or slightly longer |

**What the pause changes:** there is no live usage to measure. Early success criteria must rely on offline evaluation, fault-injection tests and small pilots instead of retention or traffic.

### How evidence is labelled

- **Evidence-backed:** the problem is visible in the current code.
- **Exploratory:** a promising idea whose value still needs testing.

Complexity describes scope, not time:

- **Small:** a contained change in one app.
- **Medium:** spans the API, database and web app.
- **Large:** adds a new subsystem or needs new people or processes.

### Limits of this review

Findings come from reading the code. The test suite could not be run in the review environment, the deployed site was not inspected, and the interface was assessed from its source, not in a browser.

## 3. Current state

### How an interview works today

```mermaid
flowchart LR
    P[Profile, resume, job posting] --> PL[Planner]
    PL --> Q[Fixed list of questions]
    Q --> A[Student answer]
    A --> I[Interviewer]
    A --> E[Evaluator]
    I -. reply is never shown .-> X[Discarded by the web app]
    E --> DB[(Postgres)]
    DB --> R[Reporter]
    R --> F[Feedback page]
```

### Strengths to keep

- **Clear AI roles.** This is a fixed pipeline of single model calls, not yet a multi-agent system. Planner, interviewer, evaluator and reporter each have one job.
- **Typed AI output.** Pydantic schemas constrain every response.
- **One Gemini entry point.** `call_gemini()` is a single place to add timeouts, logging and tracing.
- **A clear product position.** The evaluator is told never to score accent, filler words or delivery.
- **Good engineering examples to copy.** Transcription jobs use explicit state transitions, job-link importing blocks private network addresses, and Champion totals are computed in SQL.
- **Keyless deployment** through Workload Identity Federation.

### Findings

#### Product and AI

| # | Finding | Effect |
|---|---|---|
| 1 | The web app never uses the interviewer's `response_text` or `action` | An AI call is made for each answered question, but follow-ups never reach the student |
| 2 | The reporter receives only the [first 80 characters](../yns-api/app/core/prompts/reporter_prompt.py#L45) of each answer, and [the evaluator's quotes are dropped](../yns-api/app/core/assistants/reporter.py) | The report must quote real moments it mostly cannot see |
| 3 | [`PassionProfile`](../yns-api/app/core/schemas/student.py#L45) is never filled in, and `goals` is never set | The central YNS question is not captured, and the evaluator always sees ["none stated"](../yns-api/app/core/assistants/evaluator.py#L10) |
| 4 | High school students choose an interview type, but the [AI profile omits it](../yns-api/app/services/profile_store.py#L65) | The planner cannot tell an admissions interview from a scholarship interview. Majors are passed as target roles and colleges as interests |
| 5 | The focus area [counts exact matches](../yns-api/app/services/session_store.py#L293) of AI-written sentences | Recurring weaknesses will rarely be recognized |
| 6 | Every evaluation [must contain at least one strength](../yns-api/app/core/schemas/evaluation.py#L24) | The AI has to praise answers that have no real strength |
| 7 | Normal tests mock Gemini | Prompt or model changes can reduce quality without a test failing |

#### Reliability

| # | Finding | Effect |
|---|---|---|
| 8 | An answer is saved only after both AI calls succeed | If the AI fails and the student refreshes, the answer is lost |
| 9 | There is no way to resume an in-progress session | A refresh or dropped connection ends the interview |
| 10 | If planning fails, technical and general modes show [hardcoded questions](../yns-web/components/practice/PracticeSession.tsx#L232) | Those answers are not saved, and finishing always [shows an error](../yns-web/components/practice/PracticeSession.tsx#L432) |
| 11 | The API [does not validate the question index](../yns-api/app/api/sessions/router.py#L350), and status updates [accept any dictionary](../yns-api/app/api/sessions/router.py#L430) | Bad requests cause server errors or can touch the wrong question |
| 12 | Gemini calls set no timeout, and [every failure gets one immediate retry](../yns-api/app/services/gemini_client.py#L38) | Slow or throttled calls are handled poorly |

#### Job postings

| # | Finding | Effect |
|---|---|---|
| 13 | Saving a posting [overwrites the previous one](../yns-api/app/routers/job_postings.py#L35) | Students cannot prepare for more than one job |
| 14 | A posting becomes [lists of short phrases](../yns-api/app/core/schemas/student.py#L24), and [questions](../yns-api/app/core/schemas/session.py#L12) do not record which requirement they test | Nobody can see which parts of the job have been practiced |

#### Documentation

- `claude.md` lists Next.js 16, React 19 and Python 3.12. The code uses 14, 18 and 3.11.
- `README.md` and `claude.md` say dashboard stats live in the browser. They now come from the API.
- Both files are currently deleted in the working tree, although they remain in git. Restore them unless that was intended.

## 4. Fix before reopening

### Verification bypass and Champion access · **Highest priority**

**Problem.** `OTP_BYPASS` is on. In that mode, sign-up [accepts any code](../yns-api/app/routers/auth_otp.py#L96) but still marks the email as verified. Champion access depends only on an allowlisted email. An unverified account could therefore gain access to every student's name, email and activity.

**Actions**

1. Turn the bypass off, or limit it to a short list of test addresses.
2. Never allow the bypass for Champion emails, and refuse to start in production with it enabled.
3. **Review accounts created while it was on.** Turning it off does not undo their verified status. Remove or re-verify any that cannot be confirmed, starting with Champion emails.
4. Verify a sender domain so real codes can be delivered.

**Done when:** tests prove that a wrong code never creates an account in production settings, and all existing Champion accounts have been confirmed.

### Quick corrections

These are small, evidence-backed changes that improve quality immediately:

- Send the reporter full answers and the evaluator's quotes.
- Pass the high school interview type to the planner, evaluator and reporter.
- Allow an evaluation to contain no strengths.
- Replace the hardcoded questions with a clear retry screen.
- Validate question indexes and session status values.
- Enforce a resume size limit on the server.
- Remove the evaluator prompt's instruction to call `submit_turn_evaluation`. No such tool is passed to the model; the response schema does that job.

### Style-bias check · **Required before reopening**

YNS promises to score substance, never delivery. Today that promise is [one instruction in a prompt](../yns-api/app/core/prompts/evaluator_prompt.py#L7), and nobody has tested it. In a [small 2026 preprint](https://arxiv.org/html/2603.18765), two open models told to ignore writing style still took 0.9 to 1.35 points out of 10 off essays with non-native phrasing. Gemini was not tested, so this is a reason to measure, not proof of a fault.

Write pairs of answers with the same content and different style: filler words, informal wording, dialect and non-native phrasing. Score both. **Done when** the average difference stays within a tolerance agreed before the test is run.

### Student data

Some users are likely to be minors, and the app stores resumes, answers and contact details. No consent, account deletion or general retention feature was found. Before reopening, YNS should agree on a policy with someone qualified to advise on student privacy. The product then needs consent, data export, deletion and retention rules.

---

## 5. Flagship features

### F1. Adaptive interview orchestration

**Evidence-backed · Medium**

**Opportunity.** Real interviews turn on follow-ups such as "What was *your* part in that?" The interviewer already decides whether to advance, probe or redirect, but the result is thrown away. The system is a straight line: no role's output changes what another role does next.

**Value.** This is the largest visible improvement to practice. It also turns four isolated prompts into a system with branches, loops and shared state.

**Principle.** Add a loop only where it changes what the student experiences. More agents talking to each other is not a goal. The models give judgments, and **code decides the next step**.

**Proposed design**

```mermaid
flowchart TD
    PL[Planner] --> C{Controller: code, not a model}
    C -->|ask| S[Student answers]
    S --> I[Interviewer]
    I -->|probe or redirect, within limits| S
    I -->|advance| C
    S -. background .-> E[Evaluator]
    E --> V{Verifier}
    V -->|failed: revise once| E
    V -->|passed| L[(Evidence ledger)]
    V -->|failed twice| U[Marked unscored]
    C -->|questions finished or limit reached| R[Reporter]
    L --> R
```

| Loop | What changes for the student | Limit |
|---|---|---|
| **1. Follow-up** | Vague answers get a targeted question | One per question, plus a session cap |
| **2. Verify and revise** | Feedback with invented quotes is never shown | One revision, then marked unscored |

**Experiment after F2: replanning during an interview.** The controller moves the remaining questions toward skills the student has not shown yet, or untested job requirements when a posting is attached, at most twice per session. It waits for F2 because replanning on bad scores sends students the wrong way. Compare it with the fixed plan using simulated students: does it cover more target skills in the same number of questions? If not, remove it. This measures coverage, not whether students learn more.

**Shared state.** The **evidence ledger** is a Postgres table recording the skill, the quote, the turn, the result and the prompt version. Roles read and write the ledger instead of messaging each other, so every decision can be replayed and explained.

**Details that matter**

- The verifier starts with plain code: does the quote exist, are the dimensions valid? Use a second model call only if tests show it catches errors that code misses.
- The interviewer must not wait for the evaluator. Evaluation runs in the background, and the interview continues if it is late or fails.
- The interviewer is told to pivot into the next question but [is never given it](../yns-api/app/core/assistants/interviewer.py). Pass it in.
- Store follow-up exchanges in a child table, unique on turn and sequence number, and score the whole exchange.
- Reduce the default from eight main questions to five or six so sessions stay a similar length.

**Alternatives**

| Option | Verdict |
|---|---|
| Show the existing reply as text | Tiny change, but the student cannot respond |
| **Python controller plus Postgres state (recommended)** | Testable, and F3 already needs the same state |
| LangGraph | A recognized name with built-in checkpoints, but it adds a second state store beside F3. Reconsider if the graph outgrows readable code |
| A model as the supervisor | Slower, costs more, and makes interviews harder to compare or test |
| Agents debating or role-playing a panel | A demo gimmick. It adds cost without a clear student benefit |

**Engineering concepts:** orchestration, state machines, shared state, bounded loops, structured outputs, fallback paths.

**Prerequisites:** F3's saved answers and state rules, and a fixed skill list.

**Trade-offs:** adaptive interviews differ between students, so scores are harder to compare. Compare skills, not session averages.

**Success**

- On a labelled test set, the interviewer probes vague answers and leaves complete ones alone.
- No session exceeds its limits, including under simulated failures.
- Every quote shown to a student appears in their answer.

### F2. AI evaluation system

**Evidence-backed · Large**

**Opportunity.** YNS promises specific, truthful feedback, but nothing measures whether the AI delivers it.

**Value.** Students can trust the feedback, and the team can change prompts or models with evidence.

**Part A: a better evaluator**

Today one prompt scores every dimension together, with no example answers.

1. Extract the student's claims and exact quotes.
2. Score each dimension separately against low, middle and high example answers.
3. Compute the overall score in code instead of asking the model for it.

In a [study of 1,001 admissions-interview responses](https://arxiv.org/html/2602.02360), scoring each criterion separately raised agreement with humans (QWK) from 0.363 to 0.533 on one question. That is a similar task, not the same one, so compare both designs on YNS answers before switching.

**Part B: checks that prove it works**

| Layer | What it checks |
|---|---|
| **1. Deterministic checks** | Every quote appears in the answer, scores use the right rubric, required fields are useful |
| **2. Stability checks** | The same answer receives similar scores across repeated runs |
| **3. Fairness checks** | Adding filler words or changing dialect without changing substance does not change the score |
| **4. Human agreement** | AI scores are compared with those of people, as described below |
| **5. Simulated students** | Full interviews with vague, rambling, nervous and hostile personas expose loops, repeated questions and broken flows. About five personas are enough |
| **6. Regression gate** | Prompt and model changes are compared with the current version before release |

Start with 50–100 synthetic or consented answers covering all three audiences and a range of quality. Version the prompts, model and dataset together. Keep some examples hidden from prompt tuning so results stay honest.

**Simulated students are a test tool, not a feature.** In [one study of AI interviewers](https://arxiv.org/abs/2610.12023), simulated results tracked human ones closely (average correlation 0.86), but those were research interviews. In [math tutoring](https://arxiv.org/html/2601.04025v1), prompted simulated students were noticeably less realistic. They can find broken interviews. They cannot show that students learn, and must never be reported as user results.

**Who labels the answers**

An AI scoring agent can do most of the volume, but **it cannot be the ground truth**. Comparing one model with another shows that they agree, not that either is right, and both may share the same style bias.

1. Write a one-page scoring guide with example answers.
2. The project owner scores 40 answers **before** seeing any AI score. A second person scores the same 40.
3. The scoring agent scores all 100, using only the guide. Use a different model family from the evaluator, and do not let the agent that wrote the answers score them.
4. On the shared 40, compare agent–human agreement with human–human agreement.
5. If they are similar, use the agent's scores for the other 60 as **reference labels**, never "human labels". If not, fix the guide or use only the human scores.

Forty answers give a rough signal, not a precise one, so report the sample size and the uncertainty. With no second person, report agreement with one human rater and say so.

**Alternatives**

- **AI judge only:** fast and cheap, but it can share the same blind spots. Use it later, once it is checked against human scores.
- **Fine-tuning:** not justified. In the admissions study above, fine-tuned models averaged 0.32 against 0.62 for prompting, even with about 1,000 labelled responses. YNS has none.

**Engineering concepts:** grounded generation, evaluation design, inter-rater agreement, calibration, robustness testing, regression testing.

**Prerequisites:** a fixed rubric vocabulary and a written scoring guide.

**Trade-offs:** separate scoring means more model calls. **Human labels are the real constraint:** without them, this is prompt tweaking and should not be described as ML. Labelling takes human time, and live-model tests cost money. Run deterministic checks on every pull request and live evaluations only when AI behavior changes.

**Success**

- All displayed quotes are verified against the answer.
- Repeated scores stay within an agreed tolerance.
- AI–human agreement approaches human–human agreement.
- At least one prompt or model decision is made using the results.

### F3. Reliable interview sessions

**Evidence-backed · Medium**

**Opportunity.** An interview is a multi-step process that depends on external AI calls. It currently assumes that each step succeeds.

**Value.** Students never lose an answer. It also provides the safe foundation that F1 and F4 need.

**Proposed design**

```mermaid
stateDiagram-v2
    [*] --> Awaiting: question shown
    Awaiting --> Saved: answer stored
    Awaiting --> Skipped: student skips
    Saved --> Evaluating
    Evaluating --> Evaluated: result valid
    Evaluating --> Failed: AI error
    Failed --> Evaluating: retry
    Evaluated --> [*]
    Skipped --> [*]
```

- Save the answer **before** calling the AI.
- Give each submission an idempotency key so retries return the original result.
- Let the server decide the current question and allowed transitions.
- Add a resume endpoint that restores the exact interview state.
- Keep unsent drafts locally, and clear them on sign-out because devices may be shared.
- Let a session finish while an evaluation is pending, then update the report when it is ready.

**Alternatives**

| Option | When it fits |
|---|---|
| Synchronous calls with saved state | Good first step and simplest to run |
| **Postgres state plus Cloud Tasks (recommended target)** | Adds managed retries for background evaluation without a new database |
| Dedicated workflow engine or event sourcing | Not justified by the current workflow |

**Engineering concepts:** state machines, idempotency, optimistic concurrency, at-least-once delivery, partial failure.

**Prerequisites:** a migration process, described in [section 8](#8-infrastructure-and-operations).

**Trade-offs:** background work adds pending states that the interface must explain clearly.

**Success:** automated tests inject AI timeouts, duplicate submissions, refreshes and restarts. No acknowledged answer is lost or duplicated, and every session can be resumed or finished.

### F4. Retry and compare

**Evidence-backed · Small to medium**

**Opportunity.** Feedback is currently the end of the journey. Students cannot try an answer again.

**Value.** Students can act on feedback straight away. Without this, better feedback has nowhere to go.

**Proposed design**

1. Restrict evaluation to the seven rubric dimensions already defined in the planner prompt.
2. Keep every attempt, and compare them by dimension with the supporting quotes.
3. Coach, don't ghostwrite. Ask "What changed because of your work?" instead of supplying a polished answer.

**Deferred:** skill profiles, targeted planning and transfer checks, until there are enough real answers to support them.

**Engineering concepts:** attempt modelling, noisy measurement.

**Prerequisites:** F3 for saved attempts and F2 for scores worth comparing.

**Trade-offs:** a retry of the same question shows revision, not lasting skill. Do not describe it as proven learning.

**Success:** a student can retry from the feedback page and see what changed, and small score differences within the evaluator's normal variation are not shown as progress.

### F5. Requirement map and saved postings *(after the core works)*

**Evidence-backed for the gaps · Medium**

**Opportunity.** Students bring a specific job, but the app never shows which of its requirements they can already support, which they have practiced, and which are missing.

**Value.** It answers "What should I practice for *this* job?" It also uses text the app already has, so it does not depend on what can be found online.

#### Part 1: Requirement map

| Requirement in the posting | Student's evidence | Status |
|---|---|---|
| "Experience with SQL" | Class project on the resume | Not practiced yet |
| "Work across teams" | Answer to question 3 | Shown |
| "Python in production" | None found | Gap |

1. **Extract.** Split the posting into requirements, each with its exact quote, its type, and whether the posting calls it required or preferred. Code checks that each quote appears in the posting.
2. **Link.** Connect requirements to resume items and to answers in F1's evidence ledger, always with the supporting quote.
3. **Let the student correct it.** They can confirm, remove or add a link. "None found" means the app found nothing, not that the student lacks the skill.
4. **Set the status in code.** Use the links and evaluation results: gap, not practiced yet, thin or shown.
5. **Plan with it.** Each question records the requirements it tests. The interviewer uses them for follow-ups, and the feedback page shows the updated map.
6. **Practice gaps honestly.** Offer a question such as "You haven't used this tool. How would you answer that truthfully?"

Scoring stays on the seven shared skills. A separate rubric for each job would make scores impossible to compare.

#### Part 2: Several saved postings

1. Let students save, name, switch between and delete postings. The database already allows several per student, and sessions can already load a posting by its ID. The save endpoint and the interface are what limit them to one.
2. Record the posting ID on each session. Today only a copy of the extracted facts is kept.
3. Treat an edited posting as a new version, so past sessions keep the requirements they were based on.
4. Show shared requirements across postings, such as "3 of your 4 postings ask for SQL", with the quotes behind each group. One practice session can then prepare a student for several jobs.

**Alternatives**

| Option | Verdict |
|---|---|
| Ask the AI for one written comparison | Quick, but it cannot be checked, corrected or tracked across sessions |
| **Requirements and evidence links in Postgres (recommended)** | Traceable, testable, and reuses the evidence ledger |
| Embeddings and a vector database | Unnecessary for a few dozen requirements per student |
| A match percentage | Made-up precision that could discourage students from applying |

**Engineering concepts:** structured extraction, provenance, entity matching, versioned data, precision and recall, human correction.

**Prerequisites:** F1's evidence ledger and F2's checked scores. **Add the requirement IDs and the session's posting ID to the stage 1 contract.** They are cheap to include then and painful to add later.

**Trade-offs:** a weak link gives false confidence, which is worse than a missing one. When unsure, show "not practiced yet" instead of "shown".

**Success**

- On 15–20 hand-checked postings, extraction finds most requirements and invents none.
- Every displayed quote exists in its source.
- Wrong "shown" results are rare, and are reported separately from missed links.
- Grouped requirements across postings match human judgment on a small checked set.
- Changing or deleting a posting never alters what a past session shows.

### F6. Interview prep agent *(add-on, after F5)*

**Exploratory · Medium to large**

**Opportunity.** Students can attach a job posting, but nothing researches the company. F5 already covers how the role connects to their experience, so this agent does company research only.

**Value.** Students arrive with a short, cited brief on the employer and what the role involves.

**Proposed design.** One agent chooses its own steps from two tools: search and read a page. It runs in the background before an interview, and its brief becomes an optional planner input. **The evaluator never sees it**, so students are not marked down for missing something the agent found online.

**Why this one is an agent:** the number and type of searches vary by company. Interviews have known steps, so they stay a controlled workflow.

**Limits:** a cap on steps and cost, a source for every claim, and web pages treated as untrusted. Reuse the [private-network protection](../yns-api/app/services/job_posting_import.py) from job-posting imports. The agent never receives the resume, past answers or personal details.

**Alternative:** a fixed sequence of three searches and one summary. Build this first as the baseline. **If the agent does not beat it, ship the fixed version.** With its scope narrowed to company research, that is a real possibility.

**Engineering concepts:** tool use, planning under a budget, grounding, prompt-injection defence, agent evaluation.

**Prerequisites:** I2 for tracing and a hard cost limit per run. It does not technically depend on F1–F3. It waits until the core passes the failure tests and F5 is done, so that attention stays on the more useful work.

**Trade-offs:** small employers may have thin or wrong information online. The agent must be able to say it found nothing.

**Success:** every claim's source supports it, planted malicious pages do not change its behaviour, and reviewers prefer its briefs to the baseline.

---

## 6. Supporting features

**S1. Purpose question · Small.** Ask one optional question during onboarding: *"What problem do you want to solve?"* Pass the answer to the planner. It is central to YNS and is not collected today.

**S2. High school interview type · Small.** Pass the type the student already selects to the planner, evaluator and reporter, so an admissions interview differs from a scholarship interview.

---

## 7. Frontend overhaul

The aim is a calm, focused practice space that makes feedback easy to act on. It should not become a generic analytics dashboard.

**In scope now:** the interview room and the feedback page. Home, onboarding and the wider design system follow later, but new screens should use shared design tokens from the start.

### What the code shows

| Finding | Why it matters |
|---|---|
| 753 hardcoded hex colors across 29 component and page files | A visual change requires editing many files |
| Tailwind's `indigo`, `blue` and `violet` names all [map to red](../yns-web/tailwind.config.ts), while `sky` and `purple` map to gold | Class names do not describe what appears on screen |
| `PracticeSession.tsx` has 1,285 lines and 28 `useState` calls | Interview states are hard to understand and test |
| 30 TypeScript files are empty, including the dialog, tabs, skeleton and error boundary components | The structure suggests shared components that do not exist |
| The sidebar is added separately in eight places | Shared navigation should live in a layout |
| Secondary text `#8a7c75` has a contrast of 4.02:1 on white and 3.76:1 on cream | Below the WCAG AA minimum of 4.5:1 for normal text |
| Question feedback joins every rubric explanation into one paragraph and omits quotes | The most useful information is hard to scan |
| Failed dashboard requests fall back to default values | A student with a network problem may appear to have no progress |

### Key experiences

**1. Interview room**
- One question at a time with minimal navigation.
- The conversation, including follow-ups, stays visible.
- Voice and text are equal choices, and transcripts can be edited.
- Clear states for recording, saving, thinking, saved and failed.

**2. Feedback workspace**
- Lead with one important takeaway.
- Highlight the exact words in the answer that support each comment.
- Show rubric dimensions separately.
- Place "Try this answer again" beside the feedback, with a clear before-and-after view.

**3. Home** *(later, except "Resume interview")*
- Answer one question: "What should I practice next?"
- Offer "Resume interview" when a session is unfinished.
- Show skill growth with its evidence, then goals and streaks.

**4. Onboarding** *(later)*
- Reach the first practice question quickly.
- Ask for the resume and job posting when they become useful.
- Adapt the wording and fields to each audience.

### Technical approach

- Define semantic design tokens such as `surface`, `text-muted` and `action`.
- Build a small accessible component set, using established primitives for dialogs and tabs.
- Move the interview into a typed reducer that mirrors the server states in F3. Add a state-machine library only if the reducer becomes difficult to manage.
- Use one data-fetching approach for caching, retries and errors. TanStack Query is a reasonable candidate.
- Generate TypeScript API types from FastAPI's OpenAPI schema so the apps cannot drift apart.
- Put authenticated pages in a shared layout and handle route protection consistently.
- Delete the empty files.

**Alternative:** a full rewrite or framework change would discard working features without solving these problems. Migrate one journey at a time instead.

**Engineering concepts:** design systems, explicit UI state, accessibility, contract-first APIs, optimistic updates.

**Complexity:** large overall, but safe to divide by journey.

**Success**

- Core journeys work with a keyboard and screen reader, and meet WCAG 2.2 AA.
- Playwright covers onboarding, interview, resume, feedback and retry.
- Five to eight students can finish an interview and explain their next step without help.
- Interaction and loading performance are measured before and after on a mid-range phone.

---

## 8. Infrastructure and operations

### I1. Safe database changes

**Evidence-backed · Small to medium.** SQL migrations are applied by hand. Adopt Alembic, test migrations on a clean Postgres database in CI, and use backward-compatible steps for deployed changes. Also run the Champion database tests, which CI currently skips.

- **Concepts:** schema evolution, expand-and-contract changes.
- **Success:** a new database can be built from migrations, and every pull request tests them.

### I2. Reliable AI calls and observability

**Evidence-backed · Medium.** Add timeouts, backoff for temporary failures and a pinned `google-genai` version. Record request ID, assistant, prompt version, latency, tokens, retries and outcome. Never log answers or resumes.

- **Approach:** start with structured logs and Cloud Monitoring. Add OpenTelemetry traces with F1, so one trace shows every step, loop and retry in a turn. OpenTelemetry's generative AI conventions were [still marked as in development](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-agent-spans/) at the time of writing, so pin versions.
- **Concepts:** failure classification, tracing, service-level objectives, cost attribution.
- **Success:** the team can explain a slow turn and state the cost of a completed session.

### I3. Task queue and its Terraform

**Evidence-backed · Medium.** Background scoring needs a queue: by default, Cloud Run limits CPU once a response has been sent, so in-process background work is unreliable. Use Cloud Tasks, and describe **only the new resources** in Terraform: the queue, its service account and its permissions. Importing the existing environment is left out: it was set up by hand, students gain nothing, and a mistake could change or delete the live database. For more infrastructure depth, define a fresh test environment in Terraform instead. That is safer, but a second database costs money.

- **Concepts:** at-least-once delivery, infrastructure as code, least privilege.
- **Success:** a task delivered twice produces one evaluation, and the queue can be recreated from code.

### I4. Cost limits

**Exploratory · Small.** Add a per-user session limit, a monthly budget alert and a clear message when a limit is reached. Set the limits after measuring the cost of a typical session.

### I5. Inference speed and cost

**Evidence-backed for the waiting time, exploratory for the rest · Medium.** Depends on I2: measure first, then optimize the largest cost.

| Technique | Verdict |
|---|---|
| **Stop waiting for the evaluator** | **Do first.** Each turn waits for the slower of two calls, although only the interviewer's reply is needed to continue |
| **Stream the interviewer's reply** | Do, if measured delay is noticeable. It improves perceived speed, not total time |
| **Score dimensions in parallel** | Do, with F2. It stops separate scoring from multiplying the delay |
| **Model routing** | **Test before building.** Run a stronger model on the same scored answers. Build routing only if it is clearly better for the cost. "Tested and not worth it" is a valid result |
| **Reuse saved results** | Do. The same answer, prompt version and model should not be scored twice. This mostly helps retries and evaluation runs |
| **Gemini context caching** | **No benefit today.** Google documents a [2,048-token minimum](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/context-cache/context-cache-overview), possibly higher for newer models. The evaluator prompt is about 700 tokens. Build nothing: Gemini caches automatically, and [the client already logs cached tokens](../yns-api/app/services/gemini_client.py). Put unchanging text first in F2's longer prompts, then measure |
| **Semantic caching** | **Never for scoring.** One student could receive feedback written for another student's similar answer |
| **vLLM, quantization, GPU serving** | **Not applicable.** YNS uses a hosted model. Self-hosting would add cost and operations without helping students |

- **Concepts:** tail latency, concurrency, streaming, routing, cache keys and invalidation.
- **Success:** p95 turn time and cost per session fall from a recorded baseline without lowering F2's quality scores.

### Scaling position

There is no evidence of a scaling problem. One simple improvement is worthwhile: session history currently runs a separate query for each session. Load turns together and paginate the list.

---

## 9. Later and cut

Faster coding does not change most of these decisions. The ideas lack people, data, active students or enough benefit for the risk. Codes such as A1 refer to designs in the [appendix](#15-appendix-deferred-designs). Replanning and model routing are not listed because they are now experiments in [stage 5](#11-delivery-plan).

| Idea | Decision | What would bring it back |
|---|---|---|
| **Story bank** (A1) | Later. First choice for students | The core works and students are active |
| **Live voice** (A2) | Later. Strong demo, but could consume the project | F1–F3 are stable |
| **Skill profile and next-session planning** (A3) | Later | Enough real answers per student |
| **Full audience tracks** (A4) | Later | Someone who knows each interview type can review it |
| **Champion review** (A5) | Later | Two or three committed Champions and a privacy policy |
| **Full Terraform import** | Cut. See [I3](#i3-task-queue-and-its-terraform) for a safer alternative | A production launch is planned |
| **Confidence calibration, automated prompt tuning** (A6) | Cut for now | Several hundred human labels |
| **Real interview debriefs** (A7) | Cut for now | Active students |

## 10. What to avoid

| Idea | Why not now |
|---|---|
| Microservices or Kubernetes | Two Cloud Run services fit the current product |
| A vector database | Resumes, postings and a small story bank fit in prompts and Postgres |
| Adding agents for their own sake | F1's loops are enough. Each new role must beat a simpler version in tests |
| Predicting who gets hired, or showing a job match percentage | There is no outcome data, and it could mislead or discourage students |
| Agents that write answers or apply to jobs | They replace the practice YNS exists to provide |
| Fine-tuning | There is no evaluation dataset to justify or measure it |
| Scoring voice, accent, face or eye contact | It conflicts with YNS principles and creates fairness risks |
| Badges, leaderboards or more modes | They add surface area before the core loop works |
| Upgrading frameworks only to look modern | Upgrade for support, security or a needed feature |

---

## 11. Delivery plan

Each stage should leave the product working and demonstrable. Coding agents make writing code quick. They do not speed up decisions, review, cloud setup or human scoring, so the plan is arranged around those.

| Stage | Work | Gate before continuing |
|---|---|---|
| **0. Safe base** | Working local tests, verification fix, account review, quick corrections, first style-bias test, start of labelling | Tests run locally and in CI. No bypassed Champion access. Style bias measured |
| **1. Contract** | One agent, no parallel work: database schema, session states, API types, evaluation format, requirement and posting IDs | The owner has reviewed and approved it |
| **2. Parallel build** | Lanes A–D below | Each lane passes its own tests |
| **3. Integrate and break** | Merge, then inject timeouts, duplicates, refreshes and restarts. Run the simulated students | No lost or duplicated answers, and no session exceeds its limits |
| **4. Prove it** | Compare the old and new evaluators, repeat the style-bias test, add retry and compare, record a demo | Results written down, including any that are disappointing |
| **5. After the core** | In order: F5 requirement map, F5 saved postings, the replanning and stronger-model experiments, then F6 | Starts only if stage 4 is finished. Finish each item before the next. Experiments and F6 are kept only if they beat their baselines |

```mermaid
flowchart LR
    S0[0. Safe base] --> S1[1. Contract]
    S1 --> F3[F3 Reliable sessions]
    F3 --> F1[F1 Orchestration]
    S1 --> F2[F2 Evaluator v2]
    F1 --> F4[F4 Retry and compare]
    F2 --> F4
    F4 --> M[F5 Requirement map]
    M --> SP[F5 Saved postings]
    SP --> X[Experiments]
    X --> A[F6 Prep agent]
```

**Lanes.** Each agent works on its own branch and stays within its own files.

| Lane | Owns | Builds |
|---|---|---|
| **A. Sessions** | Session routes, session storage, models | F3, F1 controller |
| **B. AI** | Prompts, assistants, evaluation suite | F2, interviewer changes, verifier |
| **C. Web** | Interview room, feedback page | Typed interview state, follow-ups, resume |
| **D. Platform** | CI, migrations, Gemini client, Terraform | I1–I5 |

- `sessions/router.py` and `PracticeSession.tsx` are the likeliest places for conflicts. Only A edits the first, and only C the second.
- Lane C works against the agreed API types with fake responses until A is ready.
- Use one more agent as a reviewer that did not write the code. More lanes than this will outrun one person's ability to review.
- Every lane adds its [build log](#build-log) entries before its work is merged.
- **If time runs short,** stop after F3 and F1. Stage 5 can stop after any item. A finished, tested part is worth more than several unfinished ones.

### Build log

The owner will study the system in depth after it is built. Reasons and failed attempts are hard to reconstruct later, so agents record them **during** the build in one `build-log.md`, created in stage 0. Each significant decision or bug gets an entry:

| Field | What to write |
|---|---|
| **Decision or bug** | What happened, with the date, lane and commit |
| **Options** | What was chosen, what was rejected and why |
| **Cause and fix** | For bugs: the symptom, the real cause, the fix and the test that now catches it |
| **Trade-off** | What the choice costs, and what would change it |
| **Evidence** | The measurement or test result, including disappointing ones |
| **Study question** | An interview question this entry helps answer |

Never include secrets, resumes or student answers.

### Before students return

**The style-bias check must pass**, along with the privacy work in [section 4](#4-fix-before-reopening).

## 12. Measuring success

| Area | Measure | Works without live users? |
|---|---|---|
| Feedback truthfulness | Share of quotes found in the answer | Yes |
| Scoring quality | Repeatability, and agreement with human scores on 40 answers | Yes |
| Requirement map | Extraction accuracy, and the rate of wrong "shown" results, on hand-checked postings | Yes |
| Fairness | Score change when only speaking style changes | Yes |
| Reliability | Lost or duplicated answers under injected failures | Yes |
| Speed and cost | p50 and p95 turn time, cost per session | Yes, with simulated sessions |
| Usability | Unaided completion and understanding of next steps | Small pilot |
| Learning | Improvement on a new question testing the same skill | Later pilot |
| Outcomes | Confidence and self-reported interview results | Longer pilot |

Record a baseline before each major change. Treat small-pilot results as directional.

## 13. Portfolio value

Strong projects show a difficult problem, a considered decision and a measured result. A list of technologies is less convincing.

| Role | Best evidence | Questions you should be able to answer |
|---|---|---|
| **Software engineering** | F3, F1 and the interview interface | What happens if a request succeeds but its response is lost? |
| **AI engineering** | F1, F2, and later F5 and F6 | How do you know the feedback is good? Where does it fail? |
| **Infrastructure** | I1, I2, I3, I5 and background work from F3 | How do you deploy, observe and recover the system? |

| Topic employers ask about | Where YNS shows it | Honest limit |
|---|---|---|
| **Agent orchestration** | F1 controller and loops, F6 | Call it a controlled workflow with one agent, if F6 is built |
| **State management** | F3 state machine, F1 evidence ledger | Strong, real need |
| **Evaluation** | F2, F5 | Only as strong as the human labels |
| **Structured extraction** | F5 | Strong, if accuracy is measured on hand-checked postings |
| **Observability** | I2 | Strong, with traces and a cost per session |
| **Inference optimization** | I5 | API-level only. Do not claim model-serving experience |
| **Caching** | I5 saved results | Small. Do not lead with it |

**ML engineer roles need a separate project.** Nothing here trains a model.

**Agents can write the code, but they cannot take the interview.** The owner should approve the stage 1 design up front, because mistakes there are expensive to undo once four lanes depend on it, and should personally score the 40 answers. The rest can be learned in a deep review after the build, using the [build log](#build-log).

For each flagship project, keep:

- A short design record with the alternatives you rejected
- Before-and-after measurements with the method and sample size
- A failure demonstration, such as recovering from an AI timeout
- A two-minute product demo

Example résumé structure, to complete **only with measured results**:

> Built a resumable, adaptive AI interview system using FastAPI, Postgres and Gemini; preserved **[N of N]** acknowledged answers across **[N]** injected-failure tests.

> Designed an evaluation pipeline for AI feedback using **[N]** human-scored answers; improved agreement from **[baseline]** to **[result]** on held-out examples.

This is a team project, so describe your own contribution precisely.

## 14. Open decisions

| Decision | Recommendation |
|---|---|
| Can a student edit an answer after submission? | Keep the original and create a new attempt |
| Which interview type comes first? | Behavioral, because it applies to all three audiences |
| Should students see numeric scores? | Lead with evidence and actions, with scores secondary |
| Who is the second human scorer? | A teammate or friend, for 40 answers |
| Who owns privacy decisions? | A named YNS leader, with qualified advice |

**Next step:** complete stage 0, including the build log, then write the stage 1 contract covering F3, F1 and F5's IDs together, because they share the same data model.

---

## 15. Appendix: deferred designs

These are not in the current plan. [Section 9](#9-later-and-cut) says what would bring each one back.

### A1. Story bank

**Exploratory · Medium**

- **Opportunity:** students repeatedly need a few strong, true examples, and the app never collects them.
- **Value:** students leave with reusable material for real interviews. This is the feature most closely tied to the YNS mission.
- **Approach:** suggest stories from past answers, linked to the original text and tagged by skill. Students must confirm or edit each one.
- **Alternative:** manual entry only. It is simpler but less likely to be used.
- **Concepts:** information extraction, provenance, human confirmation.
- **Prerequisites and trade-offs:** needs reliable saved answers. Stories are personal, so students must be able to edit and delete them.
- **Success:** students confirm several stories and use them for different questions.

### A2. Live voice interview

**Exploratory · Large**

- **Opportunity:** speaking under realistic conditions is different from recording and editing an answer.
- **Approach:** prototype one spoken question with one follow-up. Compare a real-time speech model with a pipeline of streaming speech-to-text, the F1 interviewer and text-to-speech.
- **Trade-off:** a real-time model may feel more natural. A pipeline gives more control over transcripts and rules.
- **Concepts:** streaming, voice activity detection, interruptions, latency budgets, graceful fallback.
- **Risks:** accent-related transcription errors, cost, noisy environments and privacy of recordings.
- **Prerequisites:** F1, F2 and F3.
- **Success:** pilot students prefer it, transcription quality is acceptable across accents, and dropped connections preserve the interview.
- **Known limits:** Google's [Live API limits](https://firebase.google.com/docs/ai-logic/live-api/limits-and-specs) list 15-minute audio sessions, connections of about 10 minutes, no structured JSON output and preview status. Check them again before starting.

### A3. Skill profile and next-session planning

**Exploratory · Medium**

This was F1's fourth loop: the next session starts from the strengths and gaps shown in earlier ones.

- **Opportunity:** long-term progress currently relies on matching text, so recurring weaknesses are rarely recognized.
- **Approach:** show recent results per skill with the number of answers behind them. Give the planner one or two skills to develop next. Later, test the same skill with a different question.
- **Alternative:** start with a recent average. Only consider a statistical learner model if it predicts later results better than that average.
- **Concepts:** event modelling, noisy measurement, recommendation loops, learning transfer.
- **Prerequisites and trade-offs:** needs F2 and several sessions per student. One or two answers are too little evidence to steer an interview. Students may also optimize for the score, so keep numbers secondary.
- **Success:** students improve on *new* questions that test the same skill, not only on retries.

### A4. Practice tracks for each audience

**Evidence-backed · Small, then medium**

- **Opportunity:** all three audiences matter equally, but the AI mostly treats high school students as job applicants.
- **Value:** more relevant questions for every student.
- **Approach:** use shared interview logic with a separate policy for each track.

| Track | Focus |
|---|---|
| High school | Admissions, alumni, scholarship and honors interviews |
| College | Internships, limited experience, projects and coursework |
| Recent graduate | Entry-level roles, job postings and ownership |

- **Alternative:** separate prompts for every case. This is quick at first but hard to keep consistent.
- **Concepts:** domain modelling, policy as configuration.
- **Prerequisites and trade-offs:** each track needs review by someone who knows that interview type.
- **Success:** reviewers who do not know which version they are reading prefer the track-specific questions.

### A5. Champion review

**Exploratory · Medium to large**

- **Opportunity:** Champions can see activity counts but cannot help. Their judgment is also the best source of labels for F2.
- **Value:** students receive human feedback, and the AI is measured against real mentors.
- **Approach:** a student shares one session. A Champion scores selected answers without first seeing the AI scores, then leaves a comment.
- **Alternative:** give Champions access to all transcripts. It is simpler but weakens student privacy and trust.
- **Concepts:** consent, relationship-based authorization, audit logs, human-in-the-loop evaluation, disagreement analysis.
- **Prerequisites and trade-offs:** needs a privacy policy and two or three committed reviewers. Using reviews as evaluation data needs separate consent.
- **Success:** requests receive timely responses, students find them useful, and Champion labels improve F2.

### A6. Calibrated confidence and prompt tuning

**Exploratory · Medium to large**

- **Opportunity:** the AI should show less certainty when humans would disagree.
- **Approach:** use human labels to learn when scores are unreliable, then hide the number or request a review.
- **Concepts:** calibration, selective prediction, active learning.
- **Prerequisites:** F2 and several hundred human labels, for example from A5.
- **Success:** low-confidence results contain more AI–human disagreements than high-confidence results.
- **Prompt tuning:** once labels exist, try automated prompt optimization such as [GEPA](https://gepa-ai.github.io/gepa/guides/faq), and judge it on held-out examples.

### A7. Real interview debriefs

**Exploratory · Medium**

- **Opportunity:** practice should connect to actual outcomes.
- **Approach:** after an interview, students can record the topics asked, what felt difficult and the result. Use this to plan their next session.
- **Concepts:** longitudinal data, missing data, selection bias.
- **Risks:** few students may respond, outcomes have many causes, and some employers restrict sharing questions. Ask for general topics, and do not claim that YNS caused an offer.
- **Success:** enough students return to make the information useful, and it changes later practice plans.
