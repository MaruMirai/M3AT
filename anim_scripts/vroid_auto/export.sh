#!/bin/bash
# export.sh NAME: from the editor, export a VRM to the exports folder as NAME.vrm (defaults kept),
# wait for the file to finish, and come back to the editor. Exit 1 if no file appears.
cd "$(dirname "$0")"
OUT=/home/t/Programs/rimworld/M3AT/previews/vroid_2026-12-13/exports
F="$OUT/$1.vrm"; rm -f "$F"
./click.sh 2392 24; sleep 1.0          # the export icon
./click.sh 2264 44; sleep 3.0          # "Export as VRM"
./click.sh 2340 196; sleep 2.0         # Export (on the export screen)
./scroll.sh 1244 1000 80               # the VRM settings form, to its bottom
./click.sh 1236 1134                   # its Export
for i in $(seq 1 60); do sleep 1; DW=$(wmctrl -l | awk '$NF=="Export"{print $1}'); [ -n "$DW" ] && break; done
[ -z "$DW" ] && { echo "no save dialog"; exit 1; }
xdotool windowactivate --sync $DW; sleep 0.3; xdotool key ctrl+a
xdotool type --delay 15 -- "Z:${OUT//\//\\}\\$1.vrm"; sleep 0.2; xdotool key Return
for i in $(seq 1 60); do sleep 1; if [ -f "$F" ]; then s1=$(stat -c %s "$F"); sleep 1.5; s2=$(stat -c %s "$F"); [ "$s1" = "$s2" ] && [ "$s1" -gt 1000000 ] && break; fi; done
[ -f "$F" ] || { echo "no file"; exit 1; }
sleep 1; ./click.sh 24 24; sleep 2.0    # close the export screen
echo "exported $1 ($(stat -c %s "$F") bytes)"
