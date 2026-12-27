#!/bin/bash
# Session B: tests 2 and 5 on the larger database. About 2 hours 15 minutes.
# Turns everything off at the end, also after a failure or Ctrl+C. Run turn-on.sh, the
# tunnel and the seed first.
source "$(dirname "$0")/common.sh"
HERE=../infra/scaling

trap 'code=$?; trap "" INT TERM HUP; bash "$HERE/turn-off.sh" || code=1; exit $code' EXIT
trap 'exit 1' INT TERM HUP

look_at_database
if [ "$(database_setting settings.tier)" = "$SMALL" ]; then
  bash "$HERE/database-large.sh"
fi
bash "$HERE/test-2.sh"
bash "$HERE/test-5.sh"
# The next run would wait for late reports and count lost ones. The last one has no next run.
look_at_database --wait
for name in test2-limit80 test2-limit40 test2-limit20 test5-limit40 test5-limit20; do
  all_finished "$name" || stop "not every run of $name counts. Starting the session again repeats only those"
done
say "All tests of session B are done"
