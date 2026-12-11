#!/usr/bin/env bash
# Build the public (GitHub) copy of the repository from the committed HEAD.
#
# The working repository keeps everything; the public copy differs in two ways:
#   - report/ is left out (the report is submitted separately);
#   - docs/ai_use.md loses its "Open items for the author" section.
#
# Usage: bash scripts/export_public.sh [DEST]   (default: ../cxl-tiering-public)
# DEST becomes (or stays) its own git repository; this script never commits or pushes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${1:-$ROOT/../cxl-tiering-public}"
EXCLUDE=(report)

if [ -n "$(git -C "$ROOT" status --porcelain)" ]; then
  echo "warning: uncommitted changes in $ROOT are NOT exported (export uses HEAD)" >&2
fi

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
git -C "$ROOT" archive HEAD | tar -x -C "$STAGE"
for p in "${EXCLUDE[@]}"; do rm -rf "${STAGE:?}/$p"; done

# Drop the "Open items for the author" section (up to the next "## " heading or EOF).
awk '/^## Open items for the author/{skip=1; next} skip && /^## /{skip=0} !skip' \
  "$ROOT/docs/ai_use.md" > "$STAGE/docs/ai_use.md"
# Trim trailing blank lines left by the removal.
sed -i -e :a -e '/^\n*$/{$d;N;ba' -e '}' "$STAGE/docs/ai_use.md"

mkdir -p "$DEST"
[ -d "$DEST/.git" ] || git -C "$DEST" init -q -b main
rsync -a --delete --exclude=.git "$STAGE"/ "$DEST"/

echo "Public copy of $(git -C "$ROOT" rev-parse --short HEAD) written to $DEST"
git -C "$DEST" status --short | head -20
