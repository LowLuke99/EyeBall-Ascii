#!/usr/bin/env bash
# Double-click me in Finder to open EyeBall ASCII in Terminal.
cd "$(dirname "$0")"
printf '\033[8;46;150t'   # ask the terminal window for 150x46 cells (more eye detail)
sleep 0.2
./eyeball "$@"
