#!/bin/bash
# click.sh X Y [button]: click at window-relative full-size coordinates in VRoid's window.
WID=$(wmctrl -l | grep -i "VRoid Studio" | awk '{print $1}')
read X0 Y0 <<<$(xwininfo -id $WID | awk '/Absolute upper-left X/{x=$4}/Absolute upper-left Y/{y=$4}END{print x,y}')
xdotool windowactivate --sync $WID 2>/dev/null
xdotool mousemove $((X0+$1)) $((Y0+$2)) sleep 0.15 click ${3:-1}
