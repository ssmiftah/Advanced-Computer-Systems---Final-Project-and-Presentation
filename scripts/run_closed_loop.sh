#!/usr/bin/env bash
# C3: closed-loop check. Runs patched ChampSim (patches/0002-cxl-tier-model.patch) with the two-tier
# model enabled, for a few traces and policies, so policy rankings can be compared with the open-loop
# Python replay (scripts/analyze.py c3_closed_loop). Local capacity per trace = the Python run's
# capacity at local_ratio 0.25 (same page count in both simulators).
# Usage (repo root): bash scripts/run_closed_loop.sh [parallel_jobs] [warmup_instr] [sim_instr]
# A second instance may run alongside (C3_REVERSE=1 walks the job list backwards); each job takes a
# lock directory first, so instances never run the same job twice.
# Output: results/c3_closed/<trace>__<config>.{out,stats.json,tier.json}
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CS="${CHAMPSIM_DIR:-$HOME/champsim-cxl}"
JOBS="${1:-6}"
WARMUP="${2:-20000000}"
SIM="${3:-200000000}"
OUT="$ROOT/results/c3_closed"
mkdir -p "$OUT"
export CS OUT WARMUP SIM ROOT

# trace capacity_pages (local_ratio 0.25, from results/c1_main/results.csv)
TRACES="602.gcc_s-734B 2335
619.lbm_s-4268B 19544
620.omnetpp_s-874B 11763
649.fotonik3d_s-1176B 7019"

# name | env (policy settings); fixed cost 2 us unless stated
CONFIGS="static|CXL_TIER_POLICY=static
allremote|CXL_TIER_POLICY=static CXL_TIER_CAPACITY=0
breakeven|CXL_TIER_POLICY=breakeven CXL_TIER_FIXED_NS=2000
breakeven_h0.5|CXL_TIER_POLICY=breakeven CXL_TIER_H=0.5 CXL_TIER_FIXED_NS=2000
count256|CXL_TIER_POLICY=count CXL_TIER_THRESHOLD=2 CXL_TIER_MAX_MOVES=256 CXL_TIER_FIXED_NS=2000
breakeven_mig500|CXL_TIER_POLICY=breakeven CXL_TIER_FIXED_NS=500
breakeven_d0.5_mig500|CXL_TIER_POLICY=breakeven CXL_TIER_OFFSET=0.5 CXL_TIER_FIXED_NS=500"

run_one() {
  local tr="$1" cap="$2" name="$3" envs="$4"
  local base="$OUT/${tr}__${name}"
  [ -s "$base.tier.json" ] && { echo "skip $tr $name"; return; }
  mkdir "$base.lock" 2>/dev/null || { echo "busy $tr $name"; return; }
  # capacity from the trace table unless the config sets its own (allremote)
  case "$envs" in *CXL_TIER_CAPACITY=*) ;; *) envs="$envs CXL_TIER_CAPACITY=$cap" ;; esac
  env CXL_EXTRA_LATENCY_PS=70000 CXL_TIER_STATS="$base.tier.json" $envs \
    "$CS/bin/champsim" --warmup-instructions "$WARMUP" --simulation-instructions "$SIM" \
    --json "$base.stats.json" "$ROOT/traces/$tr.champsimtrace.xz" > "$base.out" 2>&1
  rmdir "$base.lock"
  echo "done $tr $name"
}
export -f run_one

while read -r tr cap; do
  while IFS='|' read -r name envs; do
    printf '%s\t%s\t%s\t%s\n' "$tr" "$cap" "$name" "$envs"
  done <<< "$CONFIGS"
done <<< "$TRACES" | { if [ "${C3_REVERSE:-0}" = 1 ]; then tac; else cat; fi; } | xargs -P "$JOBS" -d '\n' -I{} bash -c 'IFS=$'"'"'\t'"'"' read -r a b c d <<< "{}"; run_one "$a" "$b" "$c" "$d"'
echo "all done"
