#!/usr/bin/env bash
# Clone ChampSim at a pinned commit, apply this repo's patches, install deps via
# ChampSim's vcpkg submodule, configure, and build.
# Usage (from repo root, Linux or WSL): [MAKE_JOBS=N] bash scripts/setup_champsim.sh [config.json]
# Requires the system packages in docs/environment.md §2 (Ubuntu/WSL) or scripts/setup_system_rocky.sh (Rocky).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHAMPSIM_REPO="https://github.com/ChampSim/ChampSim.git"
CHAMPSIM_COMMIT="5f0be14"          # change => update docs/environment.md + log a decision
# Build outside the repo: GNU make breaks on spaces in paths (repo lives under
# "Adv. Computer Systems"), and WSL-native ext4 is much faster than /mnt/d (I-011).
CS="${CHAMPSIM_DIR:-$HOME/champsim-cxl}"
CONFIG="${1:-$ROOT/configs/champsim_baseline.json}"
mkdir -p "$(dirname "$CS")"

if [ ! -d "$CS/.git" ]; then
  git clone "$CHAMPSIM_REPO" "$CS"
fi
cd "$CS"
git fetch --depth 1 origin "$CHAMPSIM_COMMIT" 2>/dev/null || git fetch origin
git checkout -q "$CHAMPSIM_COMMIT"

# Apply our patches (idempotent: skip ones already applied).
shopt -s nullglob
for p in "$ROOT"/patches/*.patch; do
  if git apply --check "$p" 2>/dev/null; then
    git apply "$p" && echo "applied $(basename "$p")"
  else
    echo "skip $(basename "$p") (already applied or conflicts — check manually)"
  fi
done

git submodule update --init
[ -x vcpkg/vcpkg ] || vcpkg/bootstrap-vcpkg.sh -disableMetrics
vcpkg/vcpkg install

if [ -f "$CONFIG" ]; then ./config.sh "$CONFIG"; else ./config.sh; fi
make -j"${MAKE_JOBS:-$(nproc)}"   # MAKE_JOBS=2 on the shared Rocky machine (I-019)
echo "ChampSim built: $CS/bin"
