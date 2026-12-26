#!/bin/bash

dir="${XDG_CONFIG_HOME:-$HOME/.config}/rofi"

## Run
rofi \
    -show drun \
    -theme "$dir/launcher.rasi" \
    -no-show-match -no-sort
