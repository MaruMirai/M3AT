#!/bin/bash
# Capture VRoid's window (by its current geometry) to $1 (full size) and $1_small.png (half size).
read X Y W H <<<$(xwininfo -id $(wmctrl -l | grep -i "VRoid Studio" | awk '{print $1}') | awk '/Absolute upper-left X/{x=$4}/Absolute upper-left Y/{y=$4}/Width/{w=$2}/Height/{h=$2}END{print x,y,w,h}')
ffmpeg -loglevel error -y -f x11grab -video_size ${W}x${H} -i :0.0+${X},${Y} -frames:v 1 "$1.png"
ffmpeg -loglevel error -y -i "$1.png" -vf scale=iw/2:-1 "$1_small.png"
echo "$X $Y $W $H"
