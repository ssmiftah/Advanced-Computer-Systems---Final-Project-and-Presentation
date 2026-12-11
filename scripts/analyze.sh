#!/usr/bin/env bash
cd "$(dirname "$0")/.."
"$HOME/.venvs/cxl-tiering/bin/python" scripts/analyze.py "$@"
