#!/usr/bin/env bash
# Run the course sweeps in order, then the analysis. Usage: bash scripts/run_all_sweeps.sh [jobs]
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-$HOME/.venvs/cxl-tiering/bin/python}"
# default min(nproc, 8): each worker caches whole traces (~1 GB peak); the Rocky lab machine is shared (I-019)
N=$(nproc); JOBS="${1:-$(( N < 8 ? N : 8 ))}"
for s in c1_main c1_hysteresis c1_sensitivity c1_offline c2_tracker c2_ablation c2_deadzone c2_sampling c2_readsonly c1_crossover c2_tracker_lowcost c1_system_space c1_bw_space c3_python c3_python_ws; do
  echo "=== $s $(date +%T)"
  "$PY" scripts/run_sweep.py "configs/sweeps/$s.json" --jobs "$JOBS"
done
echo "=== analyze $(date +%T)"
"$PY" scripts/analyze.py
echo "all sweeps done $(date +%T)"
