#!/usr/bin/env bash
cd "$(dirname "$0")/.."
"$HOME/.venvs/cxl-tiering/bin/python" -m pytest sim/tests -q 2>&1 | tail -5
