#!/bin/bash
# Every cutanim_<take> of an autotest run made a library entry (anim_scripts/cutout_library.py), two at a time.
#   anim_scripts/cutout_library.sh <run folder> <library folder> <body> [take ...]
# (the takes named only, else every one; a take's own options from <library>/spans.txt: "<take> --span 60 --from 12")
run="$1"; lib="$2"; body="$3"; shift 3
here="$(dirname "$0")"
mkdir -p "$lib/logs"
for d in "$run"/cutanim_*/; do
    [ -d "$d" ] || continue
    take=$(basename "$d"); take=${take#cutanim_}
    if [ $# -gt 0 ] && [[ " $* " != *" $take "* ]]; then continue; fi
    opts=$(awk -v t="$take" '$1 == t { $1 = ""; print }' "$lib/spans.txt" 2>/dev/null)
    # shellcheck disable=SC2086
    python3 "$here/cutout_library.py" "$d" "$lib" "$body" $opts > "$lib/logs/${take}_$body.log" 2>&1 < /dev/null &
    # (two at a time: earlyoom kills Python first)
    while [ "$(jobs -rp | wc -l)" -ge 2 ]; do wait -n; done
done
wait
grep -h "loop\|Error\|error" "$lib"/logs/*_"$body".log | grep -v "^  " | tail -40
