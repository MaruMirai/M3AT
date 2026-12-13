# source me: WID X0 Y0 of VRoid's window
WID=$(wmctrl -l | grep -i "VRoid Studio" | awk '{print $1}')
read X0 Y0 <<<$(xwininfo -id $WID | awk '/Absolute upper-left X/{x=$4}/Absolute upper-left Y/{y=$4}END{print x,y}')
