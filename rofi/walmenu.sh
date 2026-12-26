#!/bin/bash
set -euo pipefail

cfg="${XDG_CONFIG_HOME:-$HOME/.config}"
dir="$cfg/wallpapers"
theme="$cfg/rofi/walmenu.rasi"

choice=$(ls -1 "$dir" | rofi -dmenu -i -theme "$theme") || exit 0
wallpaper="$dir/$choice"

if [[ -f "$wallpaper" ]]; then
    ln -sfn "$wallpaper" "$cfg/rofi/wallpaper.png"
    "$cfg/scripts/walswitcher.sh" "$wallpaper"
else
    echo "Image doesn't exist" >&2
    exit 1
fi
