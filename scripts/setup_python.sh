#!/usr/bin/env bash
# Create the project Python venv (outside the repo) and install pinned deps.
# Usage: bash scripts/setup_python.sh        -> venv at ${CXL_VENV:-~/.venvs/cxl-tiering}
#   PYTHON=/path/to/python3.12 bash scripts/setup_python.sh   to choose the interpreter.
# Needs Python >= 3.11 (reference: 3.12). Rocky Linux's default python3 is 3.9 -> install python3.12
# (scripts/setup_system_rocky.sh) or let this script find it.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${CXL_VENV:-$HOME/.venvs/cxl-tiering}"

pick_python() {
  for c in "${PYTHON:-}" python3.12 python3.13 python3.11 python3; do
    [ -n "$c" ] && command -v "$c" >/dev/null 2>&1 || continue
    if "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then echo "$c"; return; fi
  done
  echo "ERROR: need Python >= 3.11 (found: $(python3 --version 2>&1)). Install python3.12 or set PYTHON=." >&2
  exit 1
}
PY="$(pick_python)"
echo "using $PY ($("$PY" --version))"
"$PY" -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
if ! "$VENV/bin/pip" install -q -r "$ROOT/requirements.lock"; then
  echo "WARNING: pinned versions unavailable here; installing minimum versions from requirements.txt" >&2
  "$VENV/bin/pip" install -q -r "$ROOT/requirements.txt"
fi
"$VENV/bin/python" -c "import numpy, pandas, matplotlib, numba; print('python env OK', numpy.__version__, pandas.__version__, numba.__version__)"
