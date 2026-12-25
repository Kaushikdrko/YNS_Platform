# YNS Platform engineering assessment

**24 December 2026 · Working tree at `1cb8907` · Backend, infrastructure and systems**

The first priority is to make interview submissions and speech jobs reliable when requests overlap or processes stop. PostgreSQL already provides the coordination primitives needed for both. Keep the current deployment architecture while measuring the limits of its database connections, inference concurrency and upload memory.

## Reading guide

- [Architecture and strengths](#architecture-and-strengths)
- [Confirmed findings](#confirmed-findings)
- [Hypotheses to measure](#hypotheses-to-measure)
- [Optional enhancements](#optional-enhancements)
- [Benchmark and regression plan](#benchmark-and-regression-plan)
- [Delivery sequence](#delivery-sequence)

**Scope.** This static review covers the working tree, SQL schema and migrations, application code, representative tests, deployment documentation and GitHub Actions. No tests, live cloud inspections, load tests or cost measurements were performed. A confirmed finding describes an observable implementation property or possible execution path. Its production frequency and impact remain unknown. Examples and acceptance criteria below are proposed experiments.

**Priorities.** P1 covers correctness, recovery and release safeguards. P2 covers operational visibility, efficiency and isolation. P3 work depends on evidence of a product or capacity need. Effort estimates assume one engineer familiar with the code, include focused tests and exclude external approvals. Estimates overlap.

| ID | Priority | Decision | Complexity | Estimated days |
|---|---|---|---|---:|
| [F1](#f1-interview-submission) | P1 | Persist the final turn and completion atomically, handle replays | Medium | 4–8 |
| [F2](#f2-transcription-races) | P1 | Make terminal speech transitions conditional | Medium | 3–5 |
| [F3](#f3-audio-retention-and-recovery) | P1 | Preserve cleanup obligations across failures | Medium | 4–8 |
| [F4](#f4-interview-lifecycle) | P1 | Validate turn indices and status changes | Low–medium | 1–3 |
| [F5](#f5-release-safeguards) | P1 | Tie deployments to tested revisions and compatible schemas | Medium | 4–8 |
| [F6](#f6-inference-retries) | P2 | Bound and classify model retries | Medium | 2–5 |
| [F7](#f7-session-history) | P2 | Batch history queries and bound page size | Low–medium | 1–3 for batching |
| [F8](#f8-operational-visibility) | P2 | Correlate requests, attempts and outcomes | Medium | 3–6 |
| [F9](#f9-runtime-identities) | P2 | Separate web and API permissions | Low–medium | 1–2 |
| [H1](#h1-database-capacity) | P2 | Measure connection occupancy | Medium | 2–4 |
| [H2](#h2-inference-concurrency) | P2 | Compare execution strategies | Medium | 2–5 |
| [H3](#h3-inference-cost) | P3 | Establish cost and quality baselines | Medium | 3–7 |
| [H4](#h4-upload-memory) | P2 | Profile memory and lock duration | Low–medium | 1–3 |

## Architecture and strengths

The [deployment workflow](../../.github/workflows/deploy.yml#L59-L108) builds separate Next.js and FastAPI images. Both run on Cloud Run. The API uses [SQLAlchemy](../yns-api/app/database.py) with Cloud SQL PostgreSQL, Vertex AI for Gemini inference, and cloud storage and speech services for recordings. Firebase identity and Supabase storage configuration also appear in the deployment.

The [deployment guide](DEPLOYMENT.md#L230-L243) and [migration notes](migration.md) describe a transition away from Supabase. The [session store](../yns-api/app/services/session_store.py#L54-L96) already uses SQLAlchemy. Check the schema and revision actually serving each environment before planning migration work. Documentation alone cannot establish the live state.

| Keep | Why it matters |
|---|---|
| Managed compute and PostgreSQL | The existing services support short transactions, conditional writes and scheduled recovery without adding a distributed datastore. |
| One modular API | [Routes](../yns-api/app/api), [services](../yns-api/app/services) and [assistants](../yns-api/app/core/assistants) already provide useful boundaries for testing and refactoring. |
| Concurrent interviewer and evaluator | Their independent network waits can overlap. Preserve that benefit when setting capacity limits. |
| Database constraints | [Unique turn keys](cloudsql-schema.sql#L140) and [status checks](cloudsql-schema.sql#L65) protect persisted data across API instances. |
| Speech safeguards | [Ownership checks, row locking and WAV validation](../yns-api/app/api/speech/router.py#L96-L145) complement [server-generated object paths](../yns-api/app/services/transcription_jobs.py#L38-L42). |
| Structured model output | [Response schemas](../yns-api/app/services/gemini_client.py#L24-L51) make malformed output detectable and support deterministic tests. |
| Keyless deployment and environment separation | [Workload Identity Federation](DEPLOYMENT.md#L49) and separate projects are useful controls. Public Cloud Run ingress alone does not establish an application authentication defect. |
| Existing behavioral tests | [Skipped answers](../yns-api/tests/unit/test_session_skips.py), [speech ownership and polling](../yns-api/tests/api/test_speech_api.py) and [job transitions](../yns-api/tests/unit/test_transcription_jobs.py) provide a base for testing concurrent behavior. |

## Confirmed findings

### F1 Interview submission

**Evidence and mechanism.** [Turn submission](../yns-api/app/api/sessions/router.py#L343-L425) reads the plan and, for a nonempty answer, runs two model operations before saving. [write_turn](../yns-api/app/services/session_store.py#L70-L96) queries by session and index, then creates or overwrites a row. [Completion](../yns-api/app/services/session_store.py#L407-L415) commits separately. Both skips and answered turns have the split commit.

**Impact.** Two first submissions can both see an absent row. The unique key prevents duplicate rows, but one insert can fail after both requests have paid for inference. Existing rows can be overwritten. A crash after the final answer commits can leave the interview in progress. A lost response can trigger another evaluation with different feedback.

**Recommended design and trade-offs.**

1. Define whether a second answer is an edit or a conflict. Give a logical submission a stable identity and bind it to its owner, session, index and request content.
2. For expensive work, claim the operation in a short transaction. Run inference outside the transaction. A recoverable claim needs an expiry and a way to reject late results from superseded attempts.
3. In one transaction, verify the claim and session state, write the answer, record the replayable response and complete the interview if appropriate. Apply the same persistence boundary to skips.
4. Return the saved outcome on an identical retry. Handle changed content according to the edit policy.

An upsert is simpler and addresses the insert race alone. A durable claim adds recovery work but limits duplicate model calls. A crash after the provider accepts work can still cause a second external call unless the provider supports deduplication.

**Verification.** Use two PostgreSQL connections and a fake provider. Synchronize 20 identical requests, drop a successful response, and inject failure between final writes. Require one committed outcome, matching replay responses and no partially completed interview. Count model calls separately from committed rows. Test conflicting payloads explicitly.

**Concepts.** Atomicity, idempotency, optimistic concurrency, durable claims and failure boundaries. **Complexity** is medium, 4–8 days.

### F2 Transcription races

**Evidence and mechanism.** [Creation](../yns-api/app/api/speech/router.py#L96-L145) locks the interview row. Later [poll and cancel requests](../yns-api/app/api/speech/router.py#L214-L326) independently [read the job](../yns-api/app/services/transcription_jobs.py#L77-L93). The [transition guard](../yns-api/app/services/transcription_jobs.py#L187-L199) validates the status held by the ORM object.

| Step | Poll request | Cancel request |
|---|---|---|
| 1 | Reads processing | Reads processing |
| 2 | Calls provider | Cancels and commits cancelled |
| 3 | Receives completion and writes from its earlier snapshot | Already returned success |

**Impact.** A successful cancellation can be followed by a completed record. Reversing the write order can discard a completed result. The state machine is correct for sequential calls but has no shared decision point for competing writers.

**Options.** Finalize with a conditional update scoped to the job, owner and allowed predecessor status. Update transcript and error fields in that same statement. If zero rows change, reread the winner and return the defined outcome. Optimistic versioning also detects stale writes. A short row lock is easier for multi-row rules but can add waiting. Keep provider calls outside locks and persist any outstanding cancellation work.

**Verification.** Use barriers around provider completion and cancellation. Repeat with two polls, failure versus completion, and expiry versus polling. Assert that a committed terminal status never changes and that transcript fields agree with it. Count rejected stale writes separately from server errors.

**Concepts.** Lost updates, compare-and-swap, isolation and linearization points. **Complexity** is medium, 3–5 days.

### F3 Audio retention and recovery

**Evidence and mechanism.** The [job service](../yns-api/app/services/transcription_jobs.py#L8-L21) sets a 24-hour expiry. [Purge](../yns-api/app/services/transcription_jobs.py#L95-L123) selects up to 100 expired jobs. [Request-driven cleanup](../yns-api/app/api/speech/router.py#L57-L80) commits metadata deletion before attempting remote cancellation and object removal. [Creation](../yns-api/app/api/speech/router.py#L145-L195) commits a pending job before upload and saves the remote operation name later.

| Interruption | Possible residue | Recovery requirement |
|---|---|---|
| After pending commit | A job blocks another recording | Detect stale claims and resolve or expire them |
| After upload | Audio exists without a running operation | Reconcile the stored object path |
| After remote start | Operation identifier may be unknown locally | Use provider lookup where available and document residual uncertainty |
| After purge commit | Failed deletion has no job row to retry from | Preserve a cleanup obligation until acknowledged |
| No speech traffic | Expired records wait for another request | Run cleanup independently of user traffic |

**Impact.** Application expiry does not guarantee physical deletion. Cleanup can also add remote calls to a user request. An external bucket lifecycle rule may mitigate retention risk, but its configuration was not verified.

**Options.** Retain cleanup state or transactionally enqueue a minimal deletion record before purging sensitive metadata. Run bounded scheduled batches, retry transient failures and treat an already absent object as success. Verify a bucket lifecycle rule as a fallback. A scheduler adds an operational dependency. Lifecycle rules alone cannot reconcile database state or remote operations.

**Verification.** Terminate a test process at each boundary above. Simulate failed deletion, duplicate cleanup and a backlog exceeding 100 jobs. Measure oldest pending age, expired rows, overdue objects, time to physical deletion and retry exhaustion. Check storage independently of database counts.

**Concepts.** Reconciliation, compensating actions, durable work, eventual consistency and retention. **Complexity** is medium, 4–8 days.

### F4 Interview lifecycle

**Evidence and mechanism.** [SubmitTurnRequest](../yns-api/app/api/sessions/models.py#L20-L22) accepts an integer that the [router](../yns-api/app/api/sessions/router.py#L343-L355) uses directly as a Python list index. [Status updates](../yns-api/app/api/sessions/router.py#L428-L435) accept a dictionary and read a required key directly. The [database check](cloudsql-schema.sql#L65) restricts status values without defining legal transitions.

**Impact.** Negative indices can select unintended questions. Missing keys and out-of-range indices can reach the [generic 500 handler](../yns-api/app/middleware/error_handler.py). Late edits can leave [stored reports](../yns-api/app/api/reports/router.py#L27-L71) inconsistent with the answers used to generate them.

**Options.** Use typed status requests and nonnegative indices, validate against the loaded plan, then enforce allowed transitions at write time. Decide whether reopening and edits are supported. Disallowing edits is simpler. Supporting them requires invalidating or versioning dependent reports. Set answer length limits using actual product needs.

**Verification.** Cover indices −1, 0, the final valid position and the plan length. Test missing status, repeated completion, late answers and report reads after edits. Require controlled validation or conflict responses and no writes or provider calls on rejected input.

**Concepts.** Domain invariants, boundary validation, derived data and HTTP semantics. **Complexity** is low–medium, 1–3 days.

### F5 Release safeguards

**Evidence and mechanism.** [CI](../../.github/workflows/ci.yml#L1-L82) compiles Python, excludes integration tests, checks TypeScript and builds images. [Deployment](../../.github/workflows/deploy.yml#L1-L28) independently triggers on main pushes and supports manual releases. The workflow contains no explicit dependency on CI success or database migration step. [Session integration tests](../yns-api/tests/integration/test_session_flow.py) exercise assistants. [Skip tests](../yns-api/tests/unit/test_session_skips.py) mock persistence.

**Impact.** Staging can start deploying while CI is still running. A revision may require schema changes that have not been applied. External branch protection, reviewers and migration procedures may reduce exposure. Their actual configuration is unknown.

**Options.** Bind deployment to the exact successful revision. Check schema compatibility before rollout, promote identifiable image digests, smoke-test the deployed API and document a rollback path compatible with the schema. Add disposable PostgreSQL tests to pull requests. Keep variable-cost provider integration tests scheduled or manual. These checks add CI time and require test fixtures.

**Verification.** Demonstrate that a failed check blocks its revision, a missing migration is detected and a prior image can serve against the expanded schema. Track CI duration, flaky tests, failed releases, escaped regressions and rollback time.

**Concepts.** Artifact provenance, deployment gates, expand-and-contract migrations and integration isolation. **Complexity** is medium, 4–8 days.

### F6 Inference retries

**Evidence and mechanism.** The [Gemini wrapper](../yns-api/app/services/gemini_client.py#L36-L68) makes up to two attempts, catches every exception and appends exception text to a corrective prompt. Its latency timer restarts on each attempt. The wrapper sets no explicit overall deadline. [Two concurrent assistants](../yns-api/app/api/sessions/router.py#L386-L395) allow four application-level attempts for an answered turn, before any SDK retries.

**Impact.** A credentials error can trigger an unhelpful second call. Transient failures can cause immediate retry bursts. Raw internal error details may enter a provider request. Successful retry logs omit the first attempt's elapsed time.

| Failure | Proposed response |
|---|---|
| Invalid structured output | One bounded repair attempt with safe validation feedback |
| Temporary service error or throttling | Respect provider guidance and use jittered backoff within the remaining deadline |
| Invalid request or authentication failure | Stop and classify the error |
| Expired request budget | End the operation and record the timeout |

**Trade-offs.** Inspect SDK retry and timeout settings first. Layered retries can multiply traffic. Short deadlines protect capacity but may reject otherwise successful long responses. Record total elapsed time and per-attempt durations separately.

**Verification.** Script a fake provider to return each failure category, including failures followed by success. Assert attempt counts, safe prompts and elapsed budgets. Track recovered retries, failed-call cost and turn latency including all attempts.

**Concepts.** Deadline propagation, retry amplification, jitter and tail latency. **Complexity** is medium, 2–5 days.

### F7 Session history

**Evidence and mechanism.** The [list endpoint](../yns-api/app/api/sessions/router.py#L218-L256) fetches all user sessions. With a search query, it batches turns. Without one, it fetches turns inside the loop. The [store](../yns-api/app/services/session_store.py#L98-L115) supports a limit that the endpoint does not supply.

**Impact.** For N sessions, the ordinary path makes 1 + N session and turn queries. For 100 sessions that implies 101 queries before unrelated dependencies. This arithmetic describes round trips, not measured latency. Both branches can transfer more turn data than summaries need.

**Options.** Reuse [batched retrieval](../yns-api/app/services/session_store.py#L355-L368), then paginate with a stable ordering. Batching alone still loads the entire history. SQL projections or aggregates reduce transfer but must preserve skipped-answer and rating semantics. Search must filter before pagination to avoid missing matches. Persisted counters introduce extra consistency work.

**Verification.** Seed 10, 100 and 1,000 sessions with mixed skips and ratings. Compare identical summaries, query counts, bytes returned, memory and p95 latency. Assert bounded queries per page. Include empty histories and search matches outside the first page.

**Concepts.** N+1 queries, query planning, projection, aggregation and pagination. **Complexity** is low–medium, 1–3 days for batching and regression tests. Pagination requires additional client work.

### F8 Operational visibility

**Evidence and mechanism.** [Gemini logging](../yns-api/app/services/gemini_client.py#L60-L68) emits model, token counts and successful attempt duration. The [error handler](../yns-api/app/middleware/error_handler.py) prints unexpected tracebacks. No common application correlation scheme was evident across [API initialization](../yns-api/app/main.py), inference, database work and speech transitions. External dashboards were outside scope.

**Impact.** When a turn is slow, operators cannot reliably attribute time to pool waits, retries, model calls or persistence using these events alone. Parallel assistant durations overlap, so adding them overstates wall time.

**Options.** Start with structured events using request and operation identifiers. Record end-to-end elapsed time, assistant name, attempt, outcome, token usage, database checkout time and job age. Use bounded categories for metric labels. Keep answers, resumes, audio, transcripts, credentials and raw provider payloads out of telemetry. Add tracing only if logs cannot resolve recurring attribution questions.

**Verification.** Inject one slow database checkout and one slow evaluator separately. Confirm the responsible stage is identifiable from telemetry. Track request rate, p50/p95/p99 duration, error rate, pending work, active connections and telemetry cost. Check representative failure logs for sensitive content.

**Concepts.** Correlation, critical paths, latency distributions, saturation and metric cardinality. **Complexity** is medium, 3–6 days.

### F9 Runtime identities

**Evidence and mechanism.** The [API deployment](../../.github/workflows/deploy.yml#L71-L80) and [web deployment](../../.github/workflows/deploy.yml#L101-L108) use the same runtime service account. The [deployment guide](DEPLOYMENT.md#L239-L243) records the reason for that choice.

**Impact.** Permissions granted to the shared identity apply to both workloads. This limits independent auditing and permission changes. Effective IAM grants were not inspected, so the extent of excess access is unknown.

**Options.** Inventory required operations, create a separate web identity and grant only necessary access. Retain distinct deployment credentials. This adds identity and deployment configuration. Roll out in staging first to identify hidden dependencies.

**Verification.** Compare effective permissions, exercise normal web and API flows, confirm unnecessary backend permissions are absent from the web identity and rehearse rollback.

**Concepts.** Least privilege, workload identities and resource isolation. **Complexity** is low–medium, 1–2 days with cloud administration access.

## Hypotheses to measure

The following code patterns justify experiments. None establishes saturation, a cost overrun or a production incident.

### H1 Database capacity

**Evidence and hypothesis.** [Engine configuration](../yns-api/app/database.py#L10-L24) enables pre-ping and leaves pool sizing implicit. [Speech polling](../yns-api/app/api/speech/router.py#L214-L285) reads a job before a remote call. A connection may remain checked out during that call. [Deployment flags](../../.github/workflows/deploy.yml#L71-L80) do not establish the live scaling limits.

**Significance.** More API instances can increase aggregate connection demand. Estimate the upper bound per revision as instances × processes per instance × (pool size + overflow), then include overlapping revisions, other clients and administrative headroom.

**Experiment and decision.** Measure checkout duration, queue time, transaction age, active connections, timeouts and database CPU while increasing provider latency and concurrency independently. Verify actual pool and Cloud SQL limits. If occupancy follows provider delay, shorten transaction lifetimes and use conditional finalization from F2. Size pools against measured headroom. Smaller pools protect the database at the cost of queueing.

**Concepts.** Pooling, backpressure, capacity planning and transaction lifetime. **Complexity** is medium, 2–4 days to investigate.

### H2 Inference concurrency

**Evidence and hypothesis.** [Each answered turn](../yns-api/app/api/sessions/router.py#L386-L395) creates a two-worker executor and waits for both results in a synchronous handler. Concurrent requests may multiply threads and outbound calls enough to cause saturation.

**Significance.** Independent three- and four-second calls can ideally overlap in about four seconds. Losing this overlap would increase turn latency. Excess parallelism can also increase provider throttling.

**Experiment and decision.** Compare the current implementation and a bounded shared executor at 1, 5, 10, 25 and 50 concurrent turns against identical fake-provider delays. Record threads, resident memory, CPU, queue time, throughput, throttling and p99 latency. A bounded pool adds queueing and fairness concerns. Evaluate async I/O only if waiting threads materially limit capacity. Keep the existing implementation if it meets the measured target.

**Concepts.** I/O concurrency, worker pools, Little's Law and saturation. **Complexity** is medium, 2–5 days to benchmark.

### H3 Inference cost

**Evidence and hypothesis.** The [assistant modules](../yns-api/app/core/assistants), [turn route](../yns-api/app/api/sessions/router.py#L386-L395) and [report route](../yns-api/app/api/reports/router.py#L49-L77) imply 22 logical calls for one plan, ten answered turns with two assistants each and one report. This excludes optional processing, retries and repeated submissions. [Report storage](../yns-api/app/services/session_store.py#L381-L398) can replace a report after generation.

**Significance.** Calls have different input lengths and model costs. Call count alone cannot establish spending. Duplicate work may be cheaper to remove than redesigning prompts.

**Experiment and decision.** Use a fixed, de-identified evaluation set. Record input, output and cached tokens by assistant, billed cost per completed interview, retry share, rubric adherence and response quality. First remove accidental replays. Then test smaller prompts, alternative models or caching one change at a time. Combining assistants may reduce requests but can couple evaluation quality to conversational behavior. Preserve deliberate report regeneration.

**Concepts.** Token economics, quality evaluation, caching and cost attribution. **Complexity** is medium, 3–7 days for a baseline.

### H4 Upload memory

**Evidence and hypothesis.** The [upload route](../yns-api/app/api/speech/router.py#L96-L145) acquires an interview row lock before reading and validating up to the [25 MiB limit](../yns-api/app/services/transcription_jobs.py#L8-L10) plus a sentinel byte. Concurrent uploads may increase memory pressure and lock duration.

**Significance.** Twenty simultaneous 25 MiB buffers represent 500 MiB of payload alone. This scenario excludes parsing, SDK buffers, runtime memory and temporary storage. Actual overlap and recording sizes are unknown.

**Experiment and decision.** Measure peak resident memory, per-upload allocation, lock duration and request latency for representative and near-limit files. Compare repeated uploads to one session with distinct sessions. If needed, validate before entering the critical section while preserving authorization and rechecking mutable state under lock. Streaming reduces buffering but complicates validation. Direct uploads introduce additional ownership and cleanup obligations.

**Concepts.** Memory amplification, critical sections, streaming and admission control. **Complexity** is low–medium, 1–3 days to investigate.

## Optional enhancements

Revisit these only when measured conditions justify their ongoing operational cost.

| Candidate and evidence | Decision trigger and benefit | Trade-off and alternative | Learning | Complexity |
|---|---|---|---|---|
| Durable worker for [speech polling](../yns-api/app/api/speech/router.py#L214-L285) | Abandoned jobs miss a defined completion target even after scheduled reconciliation | Delivery retries and worker operations. Start with scheduled batches | Work queues and delivery guarantees | High |
| Infrastructure as code for [documented setup](DEPLOYMENT.md) | Repeated environment drift or slow rebuilds. Compare recreation time and configuration discrepancies | State management and importing existing resources. Begin with a verified inventory | Declarative infrastructure | Medium–high |
| Tracing across [model calls](../yns-api/app/services/gemini_client.py) | Correlated logs still leave slow requests unexplained. Compare diagnosis time | Sampling, storage and privacy costs. Start with F8 | Trace propagation | Medium |
| Summary tables for [history](../yns-api/app/api/sessions/router.py#L218-L256) | Batched paginated reads still miss the latency target. Track database time and summary mismatches | Write amplification and repair logic. Try SQL aggregation first | Materialized views and incremental aggregation | Medium |
| Canary releases for [Cloud Run deployments](../../.github/workflows/deploy.yml) | Revision regressions affect enough users to justify staged rollout. Measure errors by revision and rollback time | Low traffic can obscure regressions. Begin with smoke tests | Progressive delivery | Medium |
| Caching for [profile reads](../yns-api/app/services/profile_store.py) | Repeated identical reads dominate measured database time. Track hit rate and stale reads | Invalidation and user isolation. Prefer request-local reuse first | Cache coherence | Medium |

There is currently no measured requirement for Kubernetes, service decomposition, Kafka, sharding, multi-region operation, event sourcing, self-hosted models or a full async rewrite. Reconsider them against specific reliability, ownership, throughput or cost constraints.

## Benchmark and regression plan

### Test environment

Use an isolated API container, disposable PostgreSQL populated with synthetic data, and controllable fake inference, speech and object storage clients. Keep real-provider checks separate and explicitly budgeted. Avoid production data and infrastructure for interruption tests.

1. Record commit, image digest, schema version, process count, pool settings, container limits and provider behavior.
2. Seed identical data for each comparison. Separate cold starts from warmed steady-state runs.
3. Change one variable per run. Repeat runs and record sample sizes, errors and timeouts alongside successful latency percentiles.
4. Use independent database sessions and synchronization barriers for race tests. Arbitrary sleeps make failures difficult to reproduce.
5. Save the workload definition and results with the revision. Compare correct outcomes before comparing speed.

### Acceptance matrix

| Test | Controlled variation | Proposed acceptance criterion |
|---|---|---|
| Final submission | Retry, conflicting answers, interrupted commit | One accepted logical result and no partial completion |
| Concurrent transcription | Poll, cancellation, expiry and failure order | Terminal outcomes stay stable and fields agree |
| Retention | Process termination, deletion failures, idle traffic | No overdue objects after an agreed grace period, verified from storage |
| Invalid requests | Index limits, stale state and missing fields | Controlled client responses without unintended writes |
| History | 10, 100 and 1,000 sessions | Bounded queries per page and identical results |
| Provider faults | Invalid output, transient error, timeout and authentication failure | Classified outcomes within the attempt and time budget |
| Sustained load | Concurrency, provider delay and upload size | Stable resource use at the agreed load, with measured saturation point |
| Release | Failed CI, missing schema change and rollback | Incompatible revisions blocked and recovery demonstrated |

A provisional history target of p95 below 300 ms is useful only after specifying page size, dataset, concurrency and environment. Establish real user latency objectives from baseline measurements. Treat correctness invariants separately from performance targets.

### Regression cadence

| When | Coverage |
|---|---|
| Every pull request | Existing unit and API checks, deterministic PostgreSQL races, query counts and simulated provider failures |
| Before deployment | Tested revision identity, schema compatibility, image verification and smoke tests |
| Scheduled or after material changes | Load curves, interruption recovery, storage reconciliation and limited live model evaluations |
| After rollout | Compare errors, latency, retries, saturation and stale job age by revision |

## Delivery sequence

| Workstream | First deliverable | Exit condition | Estimated days |
|---|---|---|---:|
| 1. Interview correctness | Agree on edit and replay behavior, then add failing PostgreSQL tests | F1 and F4 invariants pass under concurrent requests and interrupted commits | 5–10 |
| 2. Speech recovery | Test competing terminal writes and preserve cleanup obligations | F2 and F3 pass cancellation, restart and deletion-failure scenarios | 5–10 |
| 3. Performance | Establish the load harness and baseline history queries | F7 has bounded query counts and H1, H2 and H4 have measured capacity curves | 4–8 |
| 4. Inference reliability | Add attempt-level telemetry before changing retries | F6 and F8 produce attributable outcomes and H3 has a cost baseline | 4–8 |
| 5. Release controls | Add database tests to CI as soon as the first cases exist | F5 and F9 pass staging deployment, permission and rollback checks | 4–8 |

These workstream estimates overlap the individual findings. They are planning ranges, not an additive schedule. Start the database test harness during the first workstream and reuse it throughout.

**First engineering decision.** Define what happens when a user resubmits the same turn with different content. That decision determines how to distinguish retries from edits, whether a completed interview can change, and when a report must be regenerated. Once settled, encode those rules in the concurrent submission tests before changing persistence.
