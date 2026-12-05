#!/bin/bash
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$HERE"
[[ -f "$ROOT/requirements.txt" ]] || ROOT="$(cd "$HERE/.." && pwd)"
REQ="$ROOT/requirements.txt"
HOME_DIR="$HOME/Library/Application Support/Mellon"
VENV="$HOME_DIR/.venv"

if [[ "$(uname -s)" != Darwin || "$(uname -m)" != arm64 ]]; then
  echo 'Mellon needs macOS on Apple Silicon. On Apple Silicon, run Terminal without Rosetta.' >&2
  exit 1
fi
[[ -f "$REQ" ]] || { echo 'requirements.txt was not found.' >&2; exit 1; }
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
mkdir -p "$HOME_DIR"
if command -v uv >/dev/null; then
  uv venv --allow-existing --python 3.12 "$VENV"
  uv pip install --python "$VENV/bin/python" -r "$REQ"
else
  PYTHON="$(command -v python3.12 || true)"
  if [[ -z "$PYTHON" && -x /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 ]]; then
    PYTHON=/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12
  fi
  if [[ -z "$PYTHON" ]]; then
    echo 'Install Python 3.12 from python.org or install uv, then run this installer again.' >&2
    exit 1
  fi
  "$PYTHON" -m venv "$VENV"
  "$VENV/bin/python" -m pip install -r "$REQ"
fi
"$VENV/bin/python" -c 'import numpy, scipy, sounddevice, mlx_whisper'
echo 'Mellon backend ready. Install BlackHole 2ch separately, choose your normal sound output, then open Mellon.'
