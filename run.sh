#!/bin/bash
# Start the bar. --dev: debug logging, and restart when the code changes.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
export PYTHONNOUSERSITE=1  # use the venv's packages, not ~/.local
exec .venv/bin/python -m hyprbar "$@"
