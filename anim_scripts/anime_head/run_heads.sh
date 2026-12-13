#!/bin/bash
# Generate heads with gen_head.py and lay each one's views out in a row: run_heads.sh <name> '<json>' ...
cd "$(dirname "$0")"
O=../../previews/anime_faces_2026-12-12/heads
mkdir -p $O
while [ $# -gt 1 ]; do
  name=$1; js=$2; shift 2
  /home/t/Programs/blender-5.2.3-linux-x64/blender -b --factory-startup -P gen_head.py -- $(realpath $O) "$(echo "$js" | python3 -c "import json,sys; d=json.loads(sys.stdin.read() or '{}'); d['tag']='$name'; print(json.dumps(d))")" 2>&1 | grep -E "TRIS|Traceback|Error" -A4 | head -12 &
  [ $(jobs -r | wc -l) -ge 4 ] && wait -n
done
wait
