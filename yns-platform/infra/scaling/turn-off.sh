#!/bin/bash
# Ends every session, wherever it stopped. It can be run again.
source "$(dirname "$0")/common.sh"
# A second Ctrl+C would leave the database running.
trap 'echo "Still turning off"' INT
# One failed step must not keep the database running, so go on and check at the end.
set +e

say "Stopping new work"
gcloud scheduler jobs pause yns-sweep --location="$REGION" --project="$PROJECT" --quiet
pause_queues() {
  local queue
  for queue in $(gcloud tasks queues list --location="$REGION" --project="$PROJECT" --format="value(name.basename())"); do
    gcloud tasks queues pause "$queue" --location="$REGION" --project="$PROJECT" --quiet
  done
}
pause_queues
echo "Waiting 2 minutes for running work to finish"
sleep 120

say "Putting the API and the worker back to one small instance"
# In brackets, so that a check that stops here doesn't stop this script too.
(api --min-instances=0 --max-instances=1 --concurrency=80 \
  --update-env-vars=DB_POOL_SIZE=3,DB_MAX_OVERFLOW=3 --remove-env-vars=DAILY_SESSION_LIMIT,REPORT_QUEUE)
(set -e; worker)
# Terraform also manages whether a queue runs, so an apply may have started it again.
pause_queues

say "Stopping the database"
if [ "$(database_setting settings.tier)" != "$SMALL" ]; then
  (database "$SMALL" --tier="$SMALL")
fi
# Google refuses while a restart or a resize is still running, so keep trying for 10 minutes.
for try in $(seq 20); do
  gcloud sql instances patch "$DATABASE" --project="$PROJECT" --quiet --activation-policy=never
  if [ "$(database_setting settings.activationPolicy)" = NEVER ]; then break; fi
  sleep 30
done

say "Checking"
good=yes
check() { # WHAT EXPECTED FOUND
  if [ "$2" = "$3" ]; then echo "ok       $1: $3"; else echo "PROBLEM  $1: ${3:-unknown}, not $2"; good=no; fi
}
check "sweep" PAUSED "$(sweep_state)"
check "queues that are not paused" 0 "$(gcloud tasks queues list --location="$REGION" --project="$PROJECT" --format=json | jq '[.[] | select(.state != "PAUSED")] | length')"
for service in yns-api yns-worker; do
  (check_serving "$service") || good=no
  check "$service warm instances" 0 "$(gcloud run services describe "$service" --region="$REGION" --project="$PROJECT" --format=json |
    jq -r '.spec.template.metadata.annotations["autoscaling.knative.dev/minScale"] // "0"')"
  check "$service most instances" 1 "$(gcloud run services describe "$service" --region="$REGION" --project="$PROJECT" --format=json |
    jq -r '.spec.template.metadata.annotations["autoscaling.knative.dev/maxScale"] // "not set"')"
done
check "worker settings that make it exit" 0 "$(gcloud run services describe yns-worker --region="$REGION" --project="$PROJECT" --format=json |
  jq '[.spec.template.spec.containers[0].env[] | select(.name == "WORKER_EXIT_AFTER_CLAIM")] | length')"
check "database size" "$SMALL" "$(database_setting settings.tier)"
check "database" NEVER "$(database_setting settings.activationPolicy)"
if [ "$good" = yes ]; then
  say "Everything is off"
else
  say "NOT everything is off. Run this again: bash ../infra/scaling/turn-off.sh"
  exit 1
fi
