# Shared by the scaling tests (item 13b). Not run on its own.
# Only the owner runs these. They cost money: see "Cost" in docs/product/engineering-plan.md.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../../yns-api"

PROJECT=yns-interview-staging
REGION=us-central1
DATABASE=yns-interview-postgres
API_URL=https://yns-api-899993224058.us-central1.run.app
SMALL=db-f1-micro
LARGE=db-custom-2-7680
RESULTS=../docs/benchmarks/staging

# The Mac must stay awake until the script ends.
caffeinate -i -w $$ &

say() { printf '\n== %s\n' "$*"; }
stop() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

# api FLAGS: changes the API, which is not in Terraform.
api() {
  gcloud run services update yns-api --region="$REGION" --project="$PROJECT" --quiet "$@"
  check_serving yns-api
}

# worker [-var NAME=VALUE]...: staging.tfvars plus these values. Without any, back to normal.
# The plan is applied without being read, so staging_plan refuses one that does anything else.
worker() {
  terraform -chdir=../infra plan -input=false -var-file=staging.tfvars "$@" -out=scaling.tfplan >/dev/null
  terraform -chdir=../infra show -json scaling.tfplan | .venv/bin/python -m scripts.staging_plan
  terraform -chdir=../infra apply -input=false scaling.tfplan
  rm -f ../infra/scaling.tfplan
  check_serving yns-worker
}

# workers COUNT POOL OVERFLOW: that many, kept warm, with queue limits to match.
workers() {
  say "$1 worker(s), pool $2 + $3"
  worker -var "worker_min_instances=$1" -var "worker_max_instances=$1" \
    -var "queue_max_concurrent_dispatches=$(($1 * 10))" -var "queue_max_dispatches_per_second=$(($1 * 5))" \
    -var "worker_db_pool_size=$2" -var "worker_db_max_overflow=$3"
}

# Succeeds if the run has results that count.
finished() {
  jq -e '.result.invalid_reason == ""' "$RESULTS/$1.json" >/dev/null 2>&1
}

# all_finished NAME: its three runs. Then its settings needn't be applied again.
all_finished() {
  finished "$1-1" && finished "$1-2" && finished "$1-3"
}

# load LABEL OPTIONS: one run. A finished run is skipped, so a test that stopped halfway
# can be started again. An invalid one is put aside and done again.
load() {
  local label=$1
  shift
  if finished "$label"; then
    say "$label is already done"
    return
  fi
  if [ -e "$RESULTS/$label.json" ] || [ -e "$RESULTS/$label.md" ]; then
    mkdir -p "$RESULTS/invalid"
    local file
    for file in "$RESULTS/$label".*; do
      mv "$file" "$RESULTS/invalid/$(date +%H%M%S)-$(basename "$file")"
    done
  fi
  say "$label"
  send "$label" "$RESULTS" "$@"
  finished "$label" || say "$label does not count. Its file says why. Starting the session again repeats it"
}

# warm_up OPTIONS: a run that never counts, because the first one after a change can be slower.
# Its files go to yns-api/.local-logs, which git and staging_collect.py ignore.
warm_up() {
  say "Warm-up, not a result"
  send "warmup-$(date +%m%d-%H%M%S)" .local-logs "$@"
}

# send LABEL FOLDER OPTIONS: the load client.
send() {
  local label=$1 folder=$2
  shift 2
  .venv/bin/python -m dotenv -f ~/.yns-staging.env run -- .venv/bin/python -m scripts.staging_load \
    --url "$API_URL" --gemini simulated --label "$label" --out "$folder" "$@"
}

# look_at_database [--wait]: prints what it is doing, with --wait once late reports are written.
# Waits up to 10 minutes for the tunnel.
look_at_database() {
  local tries
  for tries in $(seq 20); do
    if .venv/bin/python -m dotenv -f ~/.yns-staging.env run -- .venv/bin/python -m scripts.staging_database "$@"; then
      return
    fi
    sleep 30
  done
  stop "the tunnel in Terminal B does not reach the database"
}

database_setting() {
  gcloud sql instances describe "$DATABASE" --project="$PROJECT" --format="value($1)"
}

# database EXPECTED FLAGS: changes the database, then waits until it is running with that size.
# gcloud can stop waiting before a resize ends, so its own exit code decides nothing.
database() {
  local expected=$1
  shift
  gcloud sql instances patch "$DATABASE" --project="$PROJECT" --quiet "$@" || true
  local tries
  for tries in $(seq 60); do
    if [ "$(database_setting "settings.tier,state" | tr '\t' ' ')" = "$expected RUNNABLE" ]; then
      return
    fi
    sleep 15
  done
  stop "the database is not running as $expected after 15 minutes"
}

# check_serving SERVICE: its newest version gets all the traffic, and uses the fake Gemini.
# Otherwise a run would measure other settings than its label says, or cost real calls.
check_serving() {
  local service revision
  service=$(gcloud run services describe "$1" --region="$REGION" --project="$PROJECT" --format=json) || stop "could not read $1"
  revision=$(printf '%s' "$service" | jq -r '
    [.status.traffic[] | select((.percent // 0) > 0 or .tag != null)] as $used
    | if ($used | length) == 1 and $used[0].revisionName == .status.latestCreatedRevisionName
      then $used[0].revisionName else "" end')
  [ -n "$revision" ] || stop "the newest version of $1 does not get all the traffic, or an older one has a tag"
  gcloud run revisions describe "$revision" --region="$REGION" --project="$PROJECT" --format=json |
    jq -e '[.spec.containers[0].env[] | select((.name == "FAKE_GEMINI" and .value == "true")
      or (.name == "GEMINI_MODEL" and .value == "simulated"))] | length == 2' >/dev/null ||
    stop "$revision does not have the fake Gemini on"
  echo "$revision gets all the traffic and uses the fake Gemini"
}

sweep_state() {
  gcloud scheduler jobs describe yns-sweep --location="$REGION" --project="$PROJECT" --format="value(state)"
}
