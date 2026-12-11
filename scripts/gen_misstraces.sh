#!/usr/bin/env bash
# Run patched ChampSim on each trace and dump the DRAM request stream (MissRecords).
# Usage (WSL, repo root): bash scripts/gen_misstraces.sh [warmup_instr] [sim_instr] [parallel_jobs]
# Other trace lists: TRACE_LIST=scripts/traces_holdout.txt bash scripts/gen_misstraces.sh ...
# Output: results/misstraces/<trace>.bin (+ .bin.json sidecar, .out log, .stats.json)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CS="${CHAMPSIM_DIR:-$HOME/champsim-cxl}"
WARMUP="${1:-20000000}"
SIM="${2:-200000000}"
JOBS="${3:-8}"
# Calibrated so the baseline's average LLC miss latency ~110 ns (= local DRAM, Melody ASPLOS'25).
# See docs/decisions.md D-010.
EXTRA_PS="${CXL_EXTRA_LATENCY_PS:-70000}"
FREQ_MHZ=4000   # ChampSim default core frequency (champsim_config.json)
COMMIT="$(git -C "$CS" rev-parse --short HEAD)"
OUT="$ROOT/results/misstraces"
mkdir -p "$OUT"

run_one() {
  local tr="$1"; local name; name="$(basename "$tr" .champsimtrace.xz)"
  CXL_EXTRA_LATENCY_PS="$EXTRA_PS" CXL_DUMP_PATH="$OUT/$name.bin" \
    "$CS/bin/champsim" --warmup-instructions "$WARMUP" --simulation-instructions "$SIM" \
    --json "$OUT/$name.stats.json" "$tr" > "$OUT/$name.out" 2>&1
  python3 "$ROOT/scripts/make_sidecar.py" "$OUT/$name.bin" "$OUT/$name.stats.json" "$name" "$FREQ_MHZ" "$EXTRA_PS" "$COMMIT" > /dev/null
  echo "done $name"
}
export -f run_one
export CS OUT EXTRA_PS WARMUP SIM FREQ_MHZ COMMIT ROOT

sed 's/\r$//' "$(realpath "${TRACE_LIST:-$ROOT/scripts/traces.txt}")" | grep -v '^\s*$' | sed "s#^#$ROOT/traces/#" \
  | xargs -P "$JOBS" -I{} bash -c 'run_one "$@"' _ {}
echo "all done"
