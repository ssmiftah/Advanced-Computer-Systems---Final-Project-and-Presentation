#!/usr/bin/env bash
# E4: closed-loop ChampSim check of the configurations where the open-loop model says migration PAYS
# (C3 so far covered mostly losing cases). Patch 0002 tier model; outputs results/c3_e4/.
# Usage (repo root): bash scripts/run_closed_loop_e4.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CS="${CHAMPSIM_DIR:-$HOME/champsim-cxl}"
OUT="$ROOT/results/c3_e4"; mkdir -p "$OUT"
run() {  # trace capacity name envs...
  local tr=$1 cap=$2 name=$3; shift 3
  local base="$OUT/${tr}__${name}"
  [ -s "$base.tier.json" ] && return
  env CXL_EXTRA_LATENCY_PS=70000 CXL_TIER_CAPACITY="$cap" CXL_TIER_STATS="$base.tier.json" "$@" \
    "$CS/bin/champsim" --warmup-instructions 20000000 --simulation-instructions 200000000 \
    --json "$base.stats.json" "$ROOT/traces/$tr.champsimtrace.xz" > "$base.out" 2>&1
}
# gcc, local 50 %, 2 us: break-even h=0.5 (open loop 0.926)
run 602.gcc_s-734B 4670 lr0.5_static CXL_TIER_POLICY=static &
run 602.gcc_s-734B 4670 lr0.5_breakeven_h0.5 CXL_TIER_POLICY=breakeven CXL_TIER_H=0.5 CXL_TIER_FIXED_NS=2000 &
# xalancbmk, local 25 %, 2 us: break-even h=0.5 (open loop 0.932)
run 623.xalancbmk_s-700B 906 lr0.25_static CXL_TIER_POLICY=static &
run 623.xalancbmk_s-700B 906 lr0.25_breakeven_h0.5 CXL_TIER_POLICY=breakeven CXL_TIER_H=0.5 CXL_TIER_FIXED_NS=2000 &
# lbm, local 25 %, fixed cost 0: break-even h=0.5 (open loop 0.770); static = results/c3_closed
run 619.lbm_s-4268B 19544 lr0.25_breakeven_h0.5_mig0 CXL_TIER_POLICY=breakeven CXL_TIER_H=0.5 CXL_TIER_FIXED_NS=0 &
wait
echo "e4 done"
