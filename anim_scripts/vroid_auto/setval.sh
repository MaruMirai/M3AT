#!/bin/bash
# setval.sh X Y VALUE: set the number box at window coords X Y to VALUE and check it by reading the
# box back (OCR of its crop); retries up to 4 times. Exit 1 if it never reads right.
cd "$(dirname "$0")"
want=$(printf "%.3f" "$3")
for try in 1 2 3 4; do
  ./click.sh $1 $2; sleep 0.8
  xdotool key ctrl+a; sleep 0.2; xdotool key BackSpace; sleep 0.2
  xdotool type --delay 80 -- "$3"; sleep 0.3; xdotool key Return; sleep 0.8
  . ./win.sh; xdotool mousemove $((X0+1500)) $((Y0+1700)); sleep 0.2
  ./shot.sh _chk >/dev/null
  got=$(python3 ocrbox.py _chk.png $1 $2 | tr -d ' \n')
  [ "$got" = "$want" ] && { echo "ok $want"; exit 0; }
  echo "read '$got', wanted '$want' (try $try)"
done
exit 1
