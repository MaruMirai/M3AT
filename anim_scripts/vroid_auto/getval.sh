#!/bin/bash
# getval.sh X Y: read the number box at window coords X Y (pointer moved aside first).
cd "$(dirname "$0")"; . ./win.sh; xdotool mousemove $((X0+1500)) $((Y0+1700)); sleep 0.2
./shot.sh _get >/dev/null
python3 ocrbox.py _get.png $1 $2 | tr -d ' \n'
