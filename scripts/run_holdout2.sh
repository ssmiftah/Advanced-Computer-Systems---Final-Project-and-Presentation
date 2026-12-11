#!/usr/bin/env bash
# E6c (D-029): second held-out round, resumable and safe to run detached.
#   1. download the traces of scripts/traces_holdout2.txt (checksums recorded on first download)
#   2. ChampSim miss traces for those without a sidecar
#   3. trace-only signatures, c1_holdout2 sweep, analysis + scorecard against D-029
# Usage (repo root): setsid nohup bash scripts/run_holdout2.sh [jobs] > results/c1_holdout2.log 2>&1 &
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-$HOME/.venvs/cxl-tiering/bin/python}"
N=$(nproc); JOBS="${1:-$(( N < 8 ? N : 8 ))}"   # shared machine (I-019)
LIST=scripts/traces_holdout2.txt
names() { sed 's/\r$//' "$LIST" | grep -v '^\s*$' | sed 's/\.champsimtrace\.xz$//'; }

echo "=== download $(date +%T)"
TRACE_LIST="$LIST" bash scripts/fetch_traces.sh

missing=$(mktemp)
names | while read -r n; do [ -s "results/misstraces/$n.bin.json" ] || echo "$n.champsimtrace.xz"; done > "$missing"
if [ -s "$missing" ]; then
  echo "=== miss traces for $(wc -l < "$missing") traces $(date +%T)"; cat "$missing"
  TRACE_LIST="$missing" bash scripts/gen_misstraces.sh 20000000 200000000 "$JOBS"
fi
rm -f "$missing"

echo "=== signatures $(date +%T)"
"$PY" scripts/workload_signature.py
echo "=== c1_holdout2 sweep $(date +%T)"
"$PY" scripts/run_sweep.py configs/sweeps/c1_holdout2.json --jobs "$JOBS"
echo "=== analyze $(date +%T)"
"$PY" scripts/analyze.py c1_holdout2
echo "holdout2 done $(date +%T)"
