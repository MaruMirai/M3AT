#!/bin/bash
# Stacks two angles_render.py videos (before over after), each labelled, with its _slow copy, into one file.
#   anim_scripts/mocap/angles_stack.sh <before.mp4> <after.mp4> <out.mp4> "<before label>" "<after label>"
# Writes <out>.mp4 and <out>_slow.mp4. The angles are named in each tile's corner by angles_render.py's order: front,
# front right, right, back right, back left (unless --views changed them).
set -e
b=$1; a=$2; out=$3; lb=${4:-BEFORE}; la=${5:-AFTER}
names=("front" "front right" "right" "back right" "back left")
tile=${TILE:-320}
angles=""
for i in "${!names[@]}"; do
    angles+=",drawtext=text='${names[$i]}':fontcolor=white@0.8:fontsize=15:x=$((i * tile + 8)):y=h-24"
done
label() {   # <in> <text> <out>
    ffmpeg -y -loglevel error -i "$1" -vf "drawtext=text='$2':fontcolor=white:fontsize=22:box=1:boxcolor=black@0.55:boxborderw=6:x=10:y=10$angles" \
        -pix_fmt yuv420p -c:v libx264 "$3"
}
tmp=$(mktemp -d)
for s in "" _slow; do
    label "${b%.mp4}$s.mp4" "$lb" "$tmp/b.mp4"
    label "${a%.mp4}$s.mp4" "$la" "$tmp/a.mp4"
    ffmpeg -y -loglevel error -i "$tmp/b.mp4" -i "$tmp/a.mp4" -filter_complex "[0][1]vstack=2,pad=ceil(iw/2)*2:ceil(ih/2)*2" \
        -pix_fmt yuv420p -c:v libx264 "${out%.mp4}$s.mp4"
done
rm -rf "$tmp"
echo "stacked ${out%.mp4}.mp4 and _slow"
