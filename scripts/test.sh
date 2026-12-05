#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
MELLON_HOME="${MELLON_HOME:-$HOME/Library/Application Support/Mellon}"
PYTHON="${MELLON_PYTHON:-$MELLON_HOME/.venv/bin/python}"
[[ -x "$PYTHON" ]] || { echo "Run scripts/setup.sh first." >&2; exit 1; }
PYTHONPATH="$PWD/backend" "$PYTHON" -B -m unittest discover -s tests -v
