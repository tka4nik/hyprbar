#!/bin/bash
set -euo pipefail

wallpaper=${1:-}
if [[ ! -f "$wallpaper" ]]; then
    echo "Invalid path" >&2
    exit 1
fi

awww img "$wallpaper" --transition-type outer 2>/dev/null || true
sleep 2.5
wal -i "$wallpaper" 
hyprctl reload
sleep 0.2
~/.local/bin/pywalfox update
