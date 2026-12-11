#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/.."
PY="$HOME/.venvs/cxl-tiering/bin/python"
"$PY" scripts/run_sweep.py configs/sweeps/smoke.json | tail -2
"$PY" scripts/analyze.py smoke
cat results/tables/smoke_vs_static_lr0.25.csv results/tables/smoke_fk_winners.csv
