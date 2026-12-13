#!/bin/bash
# drive.sh: the slider run in chunks of 20, each followed by an A_checkN export compared with A_base;
# stops when a check drifts (> 0.1 mm), when a chunk makes no progress, or when every slider is logged.
cd "$(dirname "$0")"; E=../../previews/vroid_2026-12-13/exports
n=${1:-3}
while true; do
  before=$(wc -l < $E/sliders_log.csv)
  python3 run_sliders.py 20; rc=$?
  after=$(wc -l < $E/sliders_log.csv)
  echo "CHUNK done rc=$rc logged $before -> $after"
  ./export.sh A_check$n || { echo "CHECK EXPORT FAILED"; exit 1; }
  r=$(python3 cmp.py $E/A_base.vrm $E/A_check$n.vrm); echo "CHECK A_check$n: $r"
  mx=$(echo "$r" | awk '{print $4}')
  python3 -c "import sys; sys.exit(0 if float('$mx') < 1e-4 else 1)" || { echo "DRIFT at A_check$n"; exit 1; }
  [ $rc -ne 0 ] && { echo "RUN STOPPED rc=$rc"; exit 1; }
  [ "$after" = "$before" ] && { echo "ALL DONE or no progress"; exit 0; }
  n=$((n+1))
done
