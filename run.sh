#!/usr/bin/env bash
# DUO driver: test / gates / cycle / bench / calibrate / report / dashboard
set -u
cd "$(dirname "$0")"
CMD="${1:-cycle}"

# Single-instance lock: kernel-held fd lock, crash-safe. No stale-lock race.
# The loop owns one GPU, so two cycles must never run at once.
LOCK="/tmp/duo.lock"
exec 9>"$LOCK"
if command -v lockf >/dev/null 2>&1; then
  if ! /usr/bin/lockf -t 0 9 2>/dev/null; then
    echo "DUO already running (lock held). Refusing concurrent run."; exit 3
  fi
elif command -v flock >/dev/null 2>&1; then
  if ! flock -n 9; then
    echo "DUO already running (lock held). Refusing concurrent run."; exit 3
  fi
fi

case "$CMD" in
  test)   python3 tests/fuzz_gates.py ;;          # offline: fuzzes the spec gates, no models
  gates)  python3 teamloop.py gates ;;            # infra probes: engine reachable, ports, sandbox
  cycle)  python3 teamloop.py gates || exit 1
          python3 tests/fuzz_gates.py || exit 1   # gates cannot be trusted if they can be fuzzed open
          python3 teamloop.py cycle ;;
  bench)  python3 teamloop.py gates || exit 1
          python3 bench.py ;;
  calibrate) python3 calibrate.py ;;
  report) python3 teamloop.py report ;;
  dashboard) python3 dashboard.py ;;
  *) echo "usage: run.sh test|gates|cycle|bench|calibrate|report|dashboard"; exit 2 ;;
esac
