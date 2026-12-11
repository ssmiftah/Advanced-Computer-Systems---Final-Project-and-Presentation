#!/usr/bin/env bash
# C3 diagnostic (F-024): re-run a few closed-loop configs with the per-page overlap dump
# (CXL_TIER_PAGES) to test whether migrated pages' remote reads were latency-hidden.
# Usage (repo root): bash scripts/run_c3_diag.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CS="${CHAMPSIM_DIR:-$HOME/champsim-cxl}"
OUT="$ROOT/results/c3_diag"; mkdir -p "$OUT"
run() {  # trace capacity name envs...
  local tr=$1 cap=$2 name=$3; shift 3
  local base="$OUT/${tr}__${name}"
  [ -s "$base.pages.csv" ] && return
  env CXL_EXTRA_LATENCY_PS=70000 CXL_TIER_CAPACITY="$cap" CXL_TIER_STATS="$base.tier.json" CXL_TIER_PAGES="$base.pages.csv" "$@" \
    "$CS/bin/champsim" --warmup-instructions 20000000 --simulation-instructions 200000000 \
    --json "$base.stats.json" "$ROOT/traces/$tr.champsimtrace.xz" > "$base.out" 2>&1
}
run 649.fotonik3d_s-1176B 7019 static CXL_TIER_POLICY=static &
run 649.fotonik3d_s-1176B 7019 breakeven_mig500 CXL_TIER_POLICY=breakeven CXL_TIER_FIXED_NS=500 &
run 619.lbm_s-4268B 19544 static CXL_TIER_POLICY=static &
run 619.lbm_s-4268B 19544 breakeven_mig500 CXL_TIER_POLICY=breakeven CXL_TIER_FIXED_NS=500 &
wait
echo "diag done"
