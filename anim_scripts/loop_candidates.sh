#!/bin/bash
# Each cut-out take (cutout_frames.py --anim output) trimmed to its own seamless loop (thumb_loop.py, one pawn) and written
# as a looping transparent WebP and GIF at half size, for picking thumbnail candidates.
#   anim_scripts/loop_candidates.sh <out folder> <name>=<frames folder>[@min_span] ...
here="$(cd "$(dirname "$0")" && pwd)"
out="$1"; shift
mkdir -p "$out"
for arg in "$@"; do
    name="${arg%%=*}"; rest="${arg#*=}"; frames="${rest%@*}"; span=2; [[ $rest == *@* ]] && span="${rest##*@}"
    spec="$out/$name.json"
    printf '{"pawns": [{"frames": "%s", "scale": 1, "x": 0.5, "min_span": %s, "give": 0.01}]}' "$(realpath "$frames")" "$span" > "$spec"
    python3 "$here/thumb_loop.py" "$spec" "$spec.loop" --min 1.0 --max 3.0 | tail -1
    read a n < <(python3 -c "import json; l=json.load(open('$spec.loop'))['pawns'][0]['loop']; print(l[0], l[1])")
    tmp="$out/.$name"; rm -rf "$tmp"; mkdir -p "$tmp"
    ls "$frames"/*.png | sort | sed -n "$((a+1)),$((a+n))p" | while read f; do ln -s "$(realpath "$f")" "$tmp/"; done
    python3 "$here/cutout_frames.py" --encode "$tmp" "$out" "$name" 30 0.5 1 | tail -1
    rm -rf "$tmp"
done
