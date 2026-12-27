#!/bin/bash
# Session C: tests 3, 6 and 7, and the check of the capacity model. About 4 hours 15 minutes.
# Turns everything off at the end, also after a failure or Ctrl+C. Run turn-on.sh and
# the tunnel first. It adds the interviews itself.
source "$(dirname "$0")/common.sh"
HERE=../infra/scaling

trap 'code=$?; trap "" INT TERM HUP; bash "$HERE/turn-off.sh" || code=1; exit $code' EXIT
trap 'exit 1' INT TERM HUP

look_at_database
if [ "$(database_setting settings.tier)" = "$SMALL" ]; then
  bash "$HERE/database-large.sh"
fi
# The short ones first. If something stops the session later, less is lost.
bash "$HERE/test-model.sh"
interviews .local-logs/staging-seed.json --finish 28 --save 15 --unscored 6
bash "$HERE/test-6.sh"
bash "$HERE/test-3-and-7.sh"
# The next run would wait for late reports and count lost ones. The last one has no next run.
look_at_database --wait
for name in test6-shared test6-separate model-w2 model-w2-fast test7-zero test3-steady test3-burst test7-warm; do
  all_finished "$name" || stop "not every run of $name counts. Starting the session again repeats only those"
done
say "All tests of session C are done"
