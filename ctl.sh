#!/bin/bash
# Call an action of the running bar: ctl.sh <action> [args...]
# Without arguments, list the available actions.
set -euo pipefail
target=(org.Fabric.fabric.hyprbar /org/Fabric/fabric org.Fabric.fabric)

if [[ $# -eq 0 ]]; then
    exec busctl --user get-property "${target[@]}" Actions
fi

action=$1
shift
reply=$(busctl --user call "${target[@]}" InvokeAction sas "$action" $# "$@")
echo "${reply#bs * }"
[[ $reply != "bs true"* ]]  # true means the action failed
