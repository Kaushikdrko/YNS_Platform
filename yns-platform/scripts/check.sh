#!/usr/bin/env bash
# Every API and web check in one run. Keeps going after a failure.
# Exit status: 0 all passed, 1 a check failed, 2 nothing failed but the
# database tests did not run.

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
failed=()

run() { # run <name> <directory> <command...>
  local name="$1" directory="$2"
  shift 2
  printf '\n==> %s\n' "$name"
  (cd "$directory" && "$@")
  local status=$?
  if [ "$status" -ne 0 ]; then
    failed+=("$name (exit $status)")
  fi
}

python=.venv/bin/python
api="$root/yns-api"
web="$root/yns-web"

(cd "$api" && "$python" -m tests.integration.local_db)
database=$?
unset REQUIRE_TEST_DATABASE
case "$database" in
  0) echo "Test database is up: database tests will run."
     # If it stops before pytest reaches them, they fail instead of skipping.
     export REQUIRE_TEST_DATABASE=1 ;;
  1) echo "Test database is NOT reachable: database tests will be skipped." ;;
  *) failed+=("test database settings (exit $database)") ;;
esac

run "API tests" "$api" "$python" -m pytest -m "not integration"
run "Web types" "$web" npx tsc --noEmit
run "Web lint" "$web" npm run lint
run "Web tests" "$web" bash -c 'node --test tests/*.cjs'
run "Web build" "$web" npm run build

printf '\n==> Summary\n'
if [ "${#failed[@]}" -gt 0 ]; then
  printf 'FAILED: %s\n' "${failed[@]}"
fi
if [ "$database" -eq 1 ]; then
  echo "NOT RUN: database tests. Start the database, then run this again:"
  echo "  cd yns-platform"
  echo "  docker compose -f docker-compose.test.yml up -d --wait"
fi

[ "${#failed[@]}" -gt 0 ] && exit 1
[ "$database" -eq 1 ] && exit 2
echo "All checks passed."
