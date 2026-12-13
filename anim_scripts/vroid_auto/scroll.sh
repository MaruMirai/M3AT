#!/bin/bash
# scroll.sh X Y N: wheel N notches at window coords (N<0 up, N>0 down).
cd "$(dirname "$0")"; . ./win.sh; xdotool mousemove $((X0+$1)) $((Y0+$2))
n=$3; b=5; [ $n -lt 0 ] && { b=4; n=$((-n)); }
for ((k=0;k<n;k++)); do xdotool click $b; done; sleep 0.5
