#!/usr/bin/env bash
# E6 (D-025/D-026): held-out validation pipeline, resumable and safe to run detached.
#   1. wait for any running ChampSim miss-trace job of the held-out list; regenerate traces without a sidecar
#   2. trace-only signatures (workload_signature.py) -> class predictions are fixed by D-025
#   3. c1_holdout sweep (and c1_guard if missing), then analysis
# Usage (repo root): setsid nohup bash scripts/run_holdout.sh [jobs] > results/c1_holdout.log 2>&1 &
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-$HOME/.venvs/cxl-tiering/bin/python}"
N=$(nproc); JOBS="${1:-$(( N < 8 ? N : 8 ))}"   # shared machine (I-019)
LIST=scripts/traces_holdout.txt
names() { sed 's/\r$//' "$LIST" | grep -v '^\s*$' | sed 's/\.champsimtrace\.xz$//'; }

echo "=== wait for running miss-trace jobs $(date +%T)"
running() {   # any ChampSim job on a held-out trace? (no early-exiting pipe: pipefail would mask it)
  local n
  for n in $(names); do pgrep -f "bin/champsim.*$n" >/dev/null && return 0; done
  return 1
}
while running; do sleep 60; done

missing=$(mktemp)
names | while read -r n; do [ -s "results/misstraces/$n.bin.json" ] || echo "$n.champsimtrace.xz"; done > "$missing"
if [ -s "$missing" ]; then
  echo "=== regenerate $(wc -l < "$missing") miss traces $(date +%T)"; cat "$missing"
  TRACE_LIST="$missing" bash scripts/gen_misstraces.sh 20000000 200000000 "$JOBS"
fi
rm -f "$missing"

echo "=== signatures $(date +%T)"
"$PY" scripts/workload_signature.py
[ -s results/c1_guard/results.csv ] || "$PY" scripts/run_sweep.py configs/sweeps/c1_guard.json --jobs "$JOBS"
echo "=== c1_holdout sweep $(date +%T)"
"$PY" scripts/run_sweep.py configs/sweeps/c1_holdout.json --jobs "$JOBS"
echo "=== analyze $(date +%T)"
"$PY" scripts/analyze.py c1_system_space c1_guard c1_holdout
echo "holdout done $(date +%T)"
