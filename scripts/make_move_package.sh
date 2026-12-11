#!/usr/bin/env bash
# Build a self-contained package for moving the project to another machine.
# Usage: bash scripts/make_move_package.sh [out_dir] [memory_dir]
#   out_dir    default: <repo>/../cxl-tiering-package
#   memory_dir optional: Claude Code memory folder to include as a convenience copy
# Produces:
#   cxl-tiering-code.tar.gz   repo working tree + .git (no traces, no miss traces, no build junk)
#   cxl-tiering-data.tar      traces/*.xz + results/misstraces/* (gitignored data)
#   claude-memory.tar.gz      (only if memory_dir given)
#   SHA256SUMS, UNPACK.md
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
NAME="$(basename "$REPO")"
OUT="${1:-$REPO/../cxl-tiering-package}"
MEM="${2:-}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
cd "$REPO/.."

if [ -n "$(git -C "$REPO" status --porcelain)" ]; then
  echo "working tree not clean; commit first" >&2; exit 1
fi
COMMIT="$(git -C "$REPO" rev-parse --short HEAD)"

echo "[1/3] code archive"
tar --exclude="$NAME/traces" --exclude="$NAME/results/misstraces" \
    --exclude='__pycache__' --exclude='.pytest_cache' \
    -czf "$OUT/cxl-tiering-code.tar.gz" "$NAME"

echo "[2/3] data archive (traces already xz-compressed; stored uncompressed)"
tar -cf "$OUT/cxl-tiering-data.tar" "$NAME/traces" "$NAME/results/misstraces"

if [ -n "$MEM" ] && [ -d "$MEM" ]; then
  echo "[3/3] Claude memory copy"
  tar -C "$(dirname "$MEM")" -czf "$OUT/claude-memory.tar.gz" "$(basename "$MEM")"
fi

cat > "$OUT/UNPACK.md" <<EOF
# cxl-tiering move package

Built $(date '+%Y-%m-%d %H:%M') from commit \`$COMMIT\`. Verify first: \`sha256sum -c SHA256SUMS\`.

| File | Contents |
|---|---|
| cxl-tiering-code.tar.gz | the repo, with full git history (\`.git\`) |
| cxl-tiering-data.tar | \`traces/\` (8 SPEC CPU2017 traces) and \`results/misstraces/\` (DRAM miss traces) |
| claude-memory.tar.gz | optional: Claude Code memory notes (if present) |

## Unpack (target: Rocky Linux 8/9; any Linux works)
\`\`\`bash
sha256sum -c SHA256SUMS
cd <parent folder of your choice>         # ideally a path without spaces
tar -xzf /path/to/cxl-tiering-code.tar.gz # creates $NAME/ (with .git history)
tar -xf  /path/to/cxl-tiering-data.tar    # fills $NAME/traces and $NAME/results/misstraces
cd $NAME && git status                    # should be clean
\`\`\`

## Rebuild the environment (Rocky)
\`\`\`bash
bash scripts/setup_system_rocky.sh        # dnf packages + python3.12 (needs sudo; Rocky 8: see its gcc-toolset note)
bash scripts/setup_python.sh              # venv ~/.venvs/cxl-tiering, pinned versions (requirements.lock)
bash scripts/setup_champsim.sh            # only needed to regenerate miss traces (pinned ChampSim + patch)
~/.venvs/cxl-tiering/bin/python -m pytest sim/tests -q     # expect: 21 passed
bash scripts/smoke_check.sh               # pipeline check, seconds
bash scripts/run_all_sweeps.sh            # optional: reproduce all results (~12 min on 8 cores)
\`\`\`
Skip \`fetch_traces.sh\` and \`gen_misstraces.sh\`: the data archive already contains their output.
Details: \`docs/OVERVIEW.md\` ("Moving to another machine") and \`docs/environment.md\` §2b.

## Claude memory (optional)
Claude Code keeps per-project memory in \`~/.claude/projects/<project-path-slug>/memory/\`. The slug depends on
the new project path, so open Claude Code in the new location once, then extract the archive into that
project folder. Not required: \`CLAUDE.md\` and \`docs/\` hold everything a new session needs.
EOF

cd "$OUT"
sha256sum cxl-tiering-*.tar* $( [ -f claude-memory.tar.gz ] && echo claude-memory.tar.gz ) > SHA256SUMS
ls -lh "$OUT"
