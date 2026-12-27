#!/bin/bash
# The recovery drill (item 13c): lost tasks, 5 database restarts and dead workers, on the small
# database. About 1 hour 30 minutes. Turns everything off at the end, also after a failure or
# Ctrl+C. Run turn-on.sh and the tunnel first. It adds the interviews itself.
source "$(dirname "$0")/common.sh"
HERE=../infra/scaling

trap 'code=$?; trap "" INT TERM HUP; bash "$HERE/turn-off.sh" || code=1; exit $code' EXIT
trap 'exit 1' INT TERM HUP

RESTARTS=5
LISTS=(.local-logs/drill-seed-0.json .local-logs/drill-seed-1.json .local-logs/drill-seed-6.json)

break_it() { # LABEL FOLDER CASE
  .venv/bin/python -m dotenv -f ~/.yns-staging.env run -- .venv/bin/python -m scripts.staging_drill \
    --label "$1" --out "$2" --case "$3" --manifest "${LISTS[@]}"
}

look_at_database
[ "$(database_setting settings.tier)" = "$SMALL" ] || stop "the database is not $SMALL"
# A drill that was stopped can leave work whose tasks are gone. Only the sweep finds it.
check_serving yns-worker
open_queue scoring
if [ "$(sweep_state)" != ENABLED ]; then
  gcloud scheduler jobs resume yns-sweep --location="$REGION" --project="$PROJECT" --quiet
fi
look_at_database --wait

interviews "${LISTS[0]}" --finish 1 --save 1 --unscored 0
interviews "${LISTS[1]}" --finish 1 --save 1 --unscored 1
interviews "${LISTS[2]}" --finish 2 --save 1 --unscored 6

# The warm-up starts one interview, and today's earlier tests may have used up a student's 10.
# turn-off.sh puts the limit back.
api --update-env-vars=DAILY_SESSION_LIMIT=1000

# Also checks that Gemini is simulated, which the drill itself does not.
warm_up --manifest "${LISTS[1]}" --finish 10 --save-rate 0 --history-rate 0

one_run break_it drill-lost-tasks lost-tasks
for number in $(seq "$RESTARTS"); do
  one_run break_it "drill-database-$number" database
done

# Last, because only this one changes the worker. One task for each instance, so that a death
# interrupts nothing else, and one more instance than the queue uses, for the sweep.
if ! finished drill-dead-worker; then
  say "A worker that dies the first time it takes any work"
  worker -var worker_exit_after_claim=true -var worker_concurrency=1 -var worker_max_instances=5 \
    -var queue_max_concurrent_dispatches=4 -var worker_db_pool_size=1 -var worker_db_max_overflow=1
  one_run break_it drill-dead-worker dead-worker
fi

look_at_database --wait
for name in drill-lost-tasks drill-dead-worker $(seq -f "drill-database-%g" "$RESTARTS"); do
  finished "$name" || stop "$name does not count. Starting the drill again repeats only what is missing"
done
# A loss is a result, so its file stays and the part is not repeated.
for name in drill-lost-tasks drill-dead-worker $(seq -f "drill-database-%g" "$RESTARTS"); do
  jq -e '.result.recovered == true' "$RESULTS/$name.json" >/dev/null || stop "WORK WAS LOST in $name. Keep its file and tell the agent"
done
say "The drill is done, and nothing was lost"
