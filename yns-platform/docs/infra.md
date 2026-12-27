# Infrastructure for the scoring worker

Terraform in `infra/` describes what items 6, 12 and 13 add. **Applied to staging on 25 December 2026** (31 resources). Production has none of it.
`terraform test` passed on 24 December 2026 for item 6, and on 25 December for item 12's sweep,
timeout and third alert, and again that day for item 13's settings. Run `terraform validate` and `terraform test` again after any
change, and before the first plan.

## What is managed

| Managed | Not managed (only referred to) |
|---|---|
| Required APIs (left on after a destroy) | Project, billing |
| `scoring` queue, and a report queue if named | Cloud SQL instance and database |
| `yns-worker` service (not its image) | `yns-api` and `yns-web` services |
| `yns-sweep` Cloud Scheduler job | Its pause state |
| Accounts `yns-worker-runtime`, `yns-task-caller`, `yns-web-runtime` | The API's and the deployer's accounts |
| Grants for those accounts, and queue access for the API and worker | All existing grants |
| Three alerts, optional email channel | Secrets and their values |
| | The state bucket |

Grants:

- Worker: Cloud SQL client, Vertex AI user, read access to `database-url` only (a condition on the grant),
  add tasks to the project's queues, and act as the task caller.
- Task caller: invoke the project's Cloud Run services. The worker is the only private one. Cloud Tasks and the sweep both sign in as it.
- Web app: none.
- API's account: add tasks to the project's queues, and act as the task caller.
- Cloud Tasks' own account (`service-PROJECT_NUMBER@gcp-sa-cloudtasks.iam.gserviceaccount.com`):
  act as the task caller, and no other account. Google
  [asks for this](https://cloud.google.com/tasks/docs/creating-http-target-tasks) so that
  Cloud Tasks can sign its requests. Google creates the account when the API is enabled.
- Deployer: act as the three new accounts.

All but the "act as" grants are on the project, not on the single secret, queue or service. That way a Project IAM Admin
can apply them without Secret Manager, Cloud Run or Cloud Tasks Admin, so without being able to read secrets. The cost: a second
queue or private service in this project would be covered too. Google supports no condition for queues.

The worker refuses public requests because nothing grants `allUsers`. Roles
already granted across the project (Owner, Editor, `run.invoker`) can still
invoke it. Terraform only adds grants, so it won't remove one added by hand.

## Who can apply

`roles/editor` is **not** enough: it can't change IAM. Add Project IAM Admin and Service Account Admin (what the owner has on
staging), or use a project Owner (in production, the mentor). Creating the log alert may also need Logs Configuration Writer.

## First-time setup

Do one environment at a time, staging first.

1. Install Terraform 1.17 and sign in: `gcloud auth application-default login`.
2. Enable the two APIs Terraform needs before it can enable the others:

   ```bash
   gcloud services enable serviceusage.googleapis.com cloudresourcemanager.googleapis.com --project PROJECT
   ```

3. Create the state bucket (by hand, once):

   ```bash
   gcloud storage buckets create gs://PROJECT-tfstate --project PROJECT --location us-central1 \
     --uniform-bucket-level-access --public-access-prevention
   gcloud storage buckets update gs://PROJECT-tfstate --versioning
   ```

4. Check that the `database-url` secret exists and connects through
   `/cloudsql/PROJECT:us-central1:yns-interview-postgres`.
5. **Make the first worker image exist.** It must be an API image that contains
   `app/worker.py` with `/tasks/sweep`, already pushed to Artifact Registry. Build and push it from
   `yns-api` (or take the tag from a deploy that included the worker):

   ```bash
   IMAGE=us-central1-docker.pkg.dev/PROJECT/containers/yns-api:$(git rev-parse HEAD)
   gcloud auth configure-docker us-central1-docker.pkg.dev
   docker build --platform linux/amd64 -t "$IMAGE" . && docker push "$IMAGE"
   ```

6. Copy `terraform.tfvars.example` to `staging.tfvars` and fill it in.
7. Initialize, check and plan, from `infra/`:

   ```bash
   terraform init -backend-config="bucket=PROJECT-tfstate" -backend-config="prefix=scoring"
   terraform validate
   terraform test          # mocked; touches nothing in the cloud
   terraform plan -var-file=staging.tfvars -out=staging.tfplan
   ```

   The first `init` writes `.terraform.lock.hcl`, which fixes the exact provider
   version. Commit it. To record hashes for other machines too:
   `terraform providers lock -platform=darwin_arm64 -platform=linux_amd64`.

8. Review the plan (below), then `terraform apply staging.tfplan`. New IAM grants
   can take a few minutes; if creating the worker fails on permissions, plan and
   apply again.

To switch environments, run `terraform init -reconfigure` with the other bucket,
and only then use the other `.tfvars` file.

9. **Check who else can call the worker,** before leaving the sweep running. Terraform grants it to
   the caller account only, but project-wide roles are inherited. In production, include the
   folder's and organization's roles too:

   ```bash
   gcloud projects get-iam-policy PROJECT --flatten="bindings[].members" \
     --filter="bindings.role:(roles/run.invoker OR roles/run.admin OR roles/editor OR roles/owner)" \
     --format="table(bindings.role, bindings.members)"
   ```

   Expect people who administer the project, Google's own accounts and `yns-task-caller`. Remove `run.invoker` from
   any other app or `allUsers`, and leave the sweep paused until that is settled.

10. **Resume the sweep** (below) when real or fake AI calls are meant to start. It is created paused, and
    lost work isn't recovered until then.

## Reviewing a plan

The first plan should be **only additions** (`0 to change, 0 to destroy`), all
of them in the "Managed" column. Stop, and don't apply, if:

- anything would be changed, destroyed or replaced, unless you made that change
  in `infra/` on purpose;
- it touches `yns-api`, `yns-web`, the database, a secret's value or an existing account;
- it wants to create things that already exist (usually the wrong bucket or `.tfvars`);
- the project ID is not the one you meant;
- the worker's image would change.

## The sweep

Every 2 minutes, Cloud Scheduler sends `POST /tasks/sweep` to the worker. The sweep
looks for report jobs, revisions, and answers in finished interviews that have been
`pending` for over 2 minutes with nothing working on them, and queues them again (at
most 50 a run). After 3 requeues it marks one `failed` and logs `sweep_gave_up`.
Unfinished interviews are left alone.

It signs in as `yns-task-caller`, the account the queue already uses. That account may
only invoke the worker, and Cloud Run can't limit a grant to one path, so a separate
account could call the same things and would add only another identity to manage.

For the same reason the worker queues tasks itself (a report after the last score, and
what the sweep finds), so Terraform gives it `SCORING_MODE=queue` and the queue
settings. Its `SCORING_WORKER_URL` is Cloud Run's
[deterministic URL](https://docs.cloud.google.com/run/docs/triggering/https-request#deterministic),
because a service can't refer to its own `uri`. Cloud Run serves both.

A failed run is not retried: the next one is 2 minutes later. No alert watches the
sweep itself, so after setup check that its last run succeeded:

```bash
gcloud scheduler jobs describe yns-sweep --location us-central1 --project PROJECT
```

### Pausing it (after every staging session)

Terraform creates the job paused, because it can start paid AI calls. Left on, it wakes the worker 720 times
a day, and every run fails while the database is stopped. **Pause it before stopping the
database or pausing the queue.** With the queue paused and the sweep on, waiting work is
requeued until the sweep gives up and marks it `failed`.

```bash
gcloud scheduler jobs pause yns-sweep --location us-central1 --project PROJECT
# At the next session, after the database and queue are running:
gcloud scheduler jobs resume yns-sweep --location us-central1 --project PROJECT
```

If `sweep_job_name` or `region` was changed in the `.tfvars` file, use those values here. Then
check that it worked: `describe` (above) must show `state: PAUSED`.

Later applies leave the pause state as it is. The provider creates the job first and pauses it with a second
request, so **after every apply, even a failed one, check the state.**

### What it costs

These are estimates, not measurements. Check current prices before a session.

- Scheduler: the first 3 jobs on a billing account are free, then $0.10 a job a month.
- Worker: about 21,600 runs a month if never paused. Assuming 5 seconds each (with a cold
  start) on 1 vCPU and 512 MiB, that is inside Cloud Run's monthly free amounts if nothing
  else uses them, and about $3 a month without them.
- Database: nothing extra while it is running. The sweep doesn't start a stopped one.
- The log alert: check Cloud Monitoring's current alerting price.

## Gemini limit for the whole platform

Each process makes at most `GEMINI_MAX_CONCURRENT` calls at once (default 20). A call waits
up to 1 second for a place, then is refused as busy (503). A call that was given up on keeps
its place until it really ends. The limit is per process, and each instance runs one.

Most calls in flight across the platform:

    API cap × most API instances + worker cap × most worker instances

| Part | Cap | Most instances | Calls |
|---|---|---|---|
| API | 20 | **Not set.** `deploy.yml` passes no `--max-instances` | 20 × that number |
| Worker | `worker_concurrency` (10) | 2 | 20 |

- Terraform sets the worker's `GEMINI_MAX_CONCURRENT` from `worker_concurrency`.
- The queue sends at most 10 tasks at once, so new worker calls are normally 10 or fewer.
  Calls that were given up on can add to that, up to the worker's cap.
- Item 13 sets the number of API instances, and so the total. See [Settings for the scaling tests](#settings-for-the-scaling-tests).
- While a new revision replaces an old one, both can be calling.

## Limits and timeouts

The defaults in `variables.tf` come from a load test on 24 December 2026: one worker
on a laptop, a fake AI provider that takes 2 seconds, and 5% of attempts failing.

| At once | Scored per second | Slowest | Most database connections |
|---|---|---|---|
| 1 | 0.5 | 2.04 s | 1 |
| 5 | 2.4 | 2.04 s | 5 |
| 10 | 4.8 | 2.06 s | 7 |
| 20 | 9.4 | 2.09 s | 15 (all of them) |
| 40 | 15.8 | 2.11 s | 14 |

- The queue sends at most 10 tasks at once and 5 a second. Each instance takes 10, and
  there are at most 2. So the worker normally uses at most 10 database connections,
  and 30 students finishing 8 answers together wait about 50 seconds.
- Before applying, check the [connection budget](#connection-budget).
- The test says nothing about Gemini's own rate limit. If tasks return 503 for that,
  lower the queue's rate.
- 6 attempts, waiting 10 to 160 seconds between them (about 5 minutes in all).
  Then the task is dropped and the answer stays `pending` until the sweep finds it
  (finished interviews only) or finishing the interview queues it again.
- One worker request makes at most two Gemini calls, the second only when the first
  gave output in the wrong shape. For scoring they are limited to 30 seconds together.
  Writing a report may take 60, so the request timeout is 90, below the 120-second
  report lease. After a rate limit or outage only Cloud Tasks tries again.
- The task deadline is set per task, not on the queue. The app sets none, so Cloud
  Tasks' default of 600 seconds applies. If it ever sets `dispatchDeadline`, keep it at
  90 or more.

## Connection budget

An instance opens at most `DB_POOL_SIZE + DB_MAX_OVERFLOW` connections (5 + 10 by default). Keep this true:

    most API instances × (API pool + overflow)
      + most worker instances × (worker pool + overflow)
      + spare
      <= max_connections - reserved

- **max_connections** is read on the database, not assumed: `SHOW max_connections;`. Its default
  [follows the memory](https://docs.cloud.google.com/sql/docs/postgres/flags): about 25 for `db-f1-micro` and about 400 for 7.5 GB. Read it again after a resize.
- **Reserved** is `SHOW superuser_reserved_connections;` plus, on Postgres 16 and later, `SHOW reserved_connections;`. The app can't use these.
- **Spare: 5.** Cloud SQL's own sessions, a migration, a `psql` window and the seed script. Count what is open with
  `SELECT count(*) FROM pg_stat_activity WHERE datname IS NOT NULL;` while nothing runs. If that is over 3, raise the spare.
- **While a new revision replaces an old one, both can hold connections,** each with its own pool size. Leave room for both, or show that the old one
  is idle: a pool opens connections only for requests, keeps at most `DB_POOL_SIZE` afterwards, and an idle instance is gone
  [within 15 minutes](https://docs.cloud.google.com/run/docs/about-instance-autoscaling). Cloud Run can also go over an instance limit briefly.

| Setup | API | Worker | With 5 spare | Fits |
|---|---|---|---|---|
| Defaults, one instance each | 1 × 15 | 1 × 15 | 35 | Not in 25 |
| First session, small database | 1 × 6 | 1 × 6 | 17 | In 25 with 3 reserved (22 usable) |
| The same, while the API's old revision (pool of 15) is busy | 1 × 6 + 1 × 15 | 1 × 6 | 32 | **No.** Only with the old one idle: 17 |
| The same, while both services are replaced (step 9) and busy | 2 × 6 | 2 × 6 | 29 | **No.** Send no load until the old ones are gone |
| Larger database, as an example | 10 × 15 | 4 × 15 | 215 | In 400 |

**Nothing limits the API today.** `deploy.yml` sets no instance limit, and Cloud Run allows
[100 per revision](https://docs.cloud.google.com/run/docs/configuring/max-instances) by default, so the first row can become 1,500. Set one before any load.

A pool smaller than the requests an instance takes is safe but slower: a request without a connection waits up to 30 seconds, then fails.
In the load test above, 10 requests at once used at most 7.

## Settings for the scaling tests

`infra/scaling/` has a script for each test, run by the owner. `common.sh` passes the values below with `-var`, on top of `staging.tfvars`, so an apply with only that file
puts everything back. It applies without showing the plan, so `scripts/staging_plan.py` first refuses a plan that touches anything but the worker, the queues, the sweep or their alerts.
`turn-off.sh` ends every session. The expected results are in `benchmarks/staging/expected.md`.
`drill.sh` is the recovery drill: dead workers, lost tasks and database restarts, with `scripts/staging_drill.py`.

Every default keeps today's behavior. Worker and queue settings go in `staging.tfvars`, then plan and apply.

| Variable | Default | For |
|---|---|---|
| `worker_max_instances`, `worker_concurrency` | 2, 10 | Test 1. Raise both queue limits to match |
| `worker_min_instances` | 0 | Tests 1 and 7. Costs money while above 0 |
| `queue_max_dispatches_per_second`, `queue_max_concurrent_dispatches` | 5, 10 | Tests 1 and 5. Always the total of both queues |
| `worker_db_pool_size`, `worker_db_max_overflow` | unset (the app's 5 and 10) | Test 4 |
| `report_queue_name`, `report_queue_in_use` | empty, false | Test 6, below |
| `fake_gemini` with `gemini_model = "simulated"` | false | All tests. Refused outside staging |
| `worker_tracing` | `off` | `log`: each trace span is a log line. Set `TRACING=log` on the API too. Read them with `python -m demo.traces --gcloud`, in step 8 of `build-notes/13-owner-commands.md` |
| `worker_exit_after_claim` | false | The recovery drill. Refused outside staging. Use `worker_concurrency = 1` and 1 at once in the queue |

For test 1, one instance is `worker_max_instances = 1` with 10 at once and 5 a second. Double both queue limits for 2 instances, and again for 4.

**The API is not in Terraform,** so its settings are commands. First write down what it has now, because undoing means putting these values back:

```bash
gcloud run services describe yns-api --region us-central1 --project PROJECT --format="yaml(spec.template.metadata.annotations,spec.template.spec)"
```

Then change it. This makes a new revision; leave out what you aren't changing:

```bash
gcloud run services update yns-api --region us-central1 --project PROJECT \
  --concurrency 40 --max-instances 10 --min-instances 0 \
  --update-env-vars DB_POOL_SIZE=5,DB_MAX_OVERFLOW=10,GEMINI_MAX_CONCURRENT=20
```

- Undo: the same command with the values you wrote down. Use `default` for a limit, or `--remove-env-vars NAME`, only if it wasn't set before. On the small database,
  dropping the pool sizes or the instance limit breaks the connection budget ([reference](https://docs.cloud.google.com/sdk/gcloud/reference/run/services/update)).
- Fake Gemini on: `--update-env-vars FAKE_GEMINI=true,GEMINI_MODEL=simulated`. Off: `--update-env-vars FAKE_GEMINI=false,GEMINI_MODEL=gemini-3.5-flash-lite`.
  Switch the worker at the same time.
- Traces in the log: `--update-env-vars TRACING=log`. Off: `--remove-env-vars TRACING`.
- `deploy.yml` uses `--set-env-vars`, which replaces the whole list. **A deploy through it drops these variables.**

### Test 6: one queue or two

`queue_max_dispatches_per_second` and `queue_max_concurrent_dispatches` are the total. While the report queue is in use, its limits are taken
out of the scoring queue's, so both setups have equal capacity without any arithmetic:

| | Scoring | Reports | Total |
|---|---|---|---|
| Shared | 10 at once, 5 a second | in the same queue | 10 and 5 |
| Separate | 5 at once, 2.5 a second | 5 at once, 2.5 a second | 10 and 5 |

1. Create the queue once, with `report_queue_name = "reports"`. It stays empty and changes nothing else.
2. Separate: set `report_queue_in_use = true` and apply. Then give the API the same queue, or its reports still go to the scoring queue:

   ```bash
   gcloud run services update yns-api --region us-central1 --project PROJECT \
     --update-env-vars REPORT_QUEUE="$(terraform output -raw report_queue)"
   ```

3. Shared again: `--remove-env-vars REPORT_QUEUE` on the API first, let the report queue empty, then set `report_queue_in_use = false` and apply.

- Only reports move. Answers and revisions stay in the scoring queue, and the sweep follows the same rule.
- Switch with `report_queue_in_use`, never by clearing the name: that deletes the queue, and its name can't be reused for 3 days.
- Let both queues empty before switching, so no run starts with the other setup's tasks.
- Cloud Tasks picks each queue's burst size itself. Note `rateLimits.maxBurstSize` from `gcloud tasks queues describe` for both setups, because
  equal rates don't prove equal bursts.
- To change the split, set `report_queue_max_dispatches_per_second` and `report_queue_max_concurrent_dispatches`.

## Alerts

Without `alert_email` they show only in Cloud Monitoring.

- **Repeated failures:** more than 5 failed task attempts in 10 minutes, counted by
  Cloud Tasks (`queue/task_attempt_count`), so requests that Cloud Run refuses count
  too. Answers marked `failed` return 200 and are not counted. Google's metrics list
  gives the success code as `ok`. Check that in Metrics Explorer after the first
  successful task, because another spelling would count every success as a failure.
  With a report queue, this alert and the next cover both queues.
- **Queue not draining:** the queue held at least one task for 15 minutes
  straight. This is queue depth, not the age of any task (Cloud Tasks has no
  such metric), so steady traffic could also trigger it. It can't see a
  `pending` answer that was never queued or whose task was dropped.

- **The sweep gave up:** the worker logged `sweep_gave_up`. At most one notification
  an hour.

There is no alert on the age of `pending` answers. The sweep covers lost tasks, and
alerts only once it gives up.

## `deploy.yml` changes, to make later (not applied)

Make these after the first apply. Add GitHub Environment variables
`SCORING_MODE` (start with `direct`), `SCORING_QUEUE`, `SCORING_WORKER_URL`,
`SCORING_CALLER_ACCOUNT` and `GCP_WEB_SA`, using `terraform output`.

```yaml
    env:
      # ...existing...
      SCORING_MODE: ${{ vars.SCORING_MODE || 'direct' }}
      SCORING_QUEUE: ${{ vars.SCORING_QUEUE }}
      SCORING_WORKER_URL: ${{ vars.SCORING_WORKER_URL }}
      SCORING_CALLER_ACCOUNT: ${{ vars.SCORING_CALLER_ACCOUNT }}
      WEB_SA: ${{ vars.GCP_WEB_SA }}

      # New step, after "Build & push API image" and before the API deploy.
      # Pass only the image: Terraform owns every other setting.
      - name: Deploy scoring worker
        run: |
          gcloud run deploy yns-worker \
            --image "$API_IMAGE" \
            --region "$REGION" \
            --project "$PROJECT_ID" \
            --quiet

      # In "Deploy API to Cloud Run", append to the --set-env-vars string:
      #   ,SCORING_MODE=$SCORING_MODE,SCORING_QUEUE=$SCORING_QUEUE,SCORING_WORKER_URL=$SCORING_WORKER_URL,SCORING_CALLER_ACCOUNT=$SCORING_CALLER_ACCOUNT

      # In "Deploy web to Cloud Run", replace --service-account "$RUNTIME_SA" with:
      #   --service-account "$WEB_SA" \
```

The deploy step fails in an environment where Terraform hasn't created the
worker yet (it would try to create one with default settings), so apply
production before its first deploy with this change. The deployer must already
be able to update Cloud Run services project-wide, as it does for the API.

`GEMINI_MODEL` and `GCP_LOCATION` are now written in two places. When you change
them in `deploy.yml`, change `gemini_model` / `gcp_location` here and apply.

## Switching scoring to the queue, and back

On: apply, deploy the worker, confirm that an unauthenticated
`curl -X POST WORKER_URL/tasks/score` gets 403, set `SCORING_MODE=queue` in the
GitHub Environment and deploy. Submit an answer, close the tab, and check that
it gets scored.

Off: set `SCORING_MODE=direct` and deploy. For an emergency,
`gcloud run services update yns-api --update-env-vars SCORING_MODE=direct`, but
change the GitHub variable too or the next deploy switches it back. Leave the
queue and worker in place so tasks already queued can finish. To stop AI calls
from them, pause the sweep (above), then
`gcloud tasks queues pause scoring --location us-central1`; resume both
before switching on again. A later apply does not need either switch.

Moving the web app back: deploy it with `$RUNTIME_SA` again.

## Rebuilding from nothing

Do the first-time setup again; an existing state bucket can be reused. Then
update the GitHub variables from `terraform output` (the worker's URL may
differ). If you deleted things recently:

- A deleted queue's name [can't be reused for 3 days](https://docs.cloud.google.com/tasks/docs/deleting-appengine-queues-and-tasks). Set `queue_name` to a new one.
- A recreated service account is a new identity. Check that its grants were recreated.

To tear down: switch to `direct`, move the web app back, set
`deletion_protection = false` on the worker and apply, then `terraform destroy`.
APIs stay enabled, and nothing in the "Not managed" column is touched.
