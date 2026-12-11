#!/usr/bin/env bash
# Download the DPC-3 SPEC CPU2017 ChampSim traces listed in scripts/traces.txt
# into traces/, then verify against scripts/traces.sha256.
# Usage (from repo root, Linux/WSL): bash scripts/fetch_traces.sh
# Other lists: TRACE_LIST=scripts/traces_holdout.txt bash scripts/fetch_traces.sh (checks scripts/traces_holdout.sha256;
# the DPC-3 server publishes no checksums, so a missing .sha256 is created from the first download and kept in git).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LIST="$(realpath "${TRACE_LIST:-$ROOT/scripts/traces.txt}")"
SHA="${LIST%.txt}.sha256"
BASE_URL="${TRACE_BASE_URL:-https://dpc3.compas.cs.stonybrook.edu/champsim-traces/speccpu}"
mkdir -p "$ROOT/traces"
cd "$ROOT/traces"
# -C - resumes partial downloads; already-complete files are skipped by curl's resume.
sed 's/\r$//' "$LIST" | grep -v '^\s*$' \
  | sed "s#^#$BASE_URL/#" \
  | xargs -P 4 -n 1 curl -sS -O -C - --retry 3
if [ ! -f "$SHA" ]; then
  sed 's/\r$//' "$LIST" | grep -v '^\s*$' | xargs sha256sum -b > "$SHA"
  echo "recorded $SHA (first download)"
fi
sed 's/\r$//; s/ \*/  /' "$SHA" | sha256sum -c -
echo "Traces OK in $ROOT/traces"
