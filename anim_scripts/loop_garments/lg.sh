#!/bin/bash
# The loop-cut garments' front door, for agents and people (see README.md in this folder). From any folder:
#   lg.sh loop <command> ...        loops from the command line (loop_tool.py: list, show, rings, place, move, set,
#                                   path, even, add, remove, copy, rename, delete; "lg.sh loop help")
#   lg.sh build <out> [garment ...] builds garments.json's garments (build.py: cut, coats, skirts and dresses)
#   lg.sh try <garment ...> [...]   builds them into a scratch folder and draws them, at rest and posed (try.py)
#   lg.sh editor                    the loop editor in Blender's window (loop_editor.sh)
# RIG=<.blend> another body (default Models/v2body.blend); LOOP_LIB=<folder> a copy of loops.json and garments.json
# to work on instead of the real ones; the cutter's LOOP_* settings pass through.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
BLENDER=${BLENDER:-/home/t/Programs/blender-5.2.3-linux-x64/blender}
RIG=${RIG:-Models/v2body.blend}
case "$RIG" in /*) ;; *) RIG="$ROOT/$RIG" ;; esac
what=$1; shift || true
case "$what" in
    loop)
        cd "$ROOT"
        "$BLENDER" -b "$RIG" --python "$HERE/loop_tool.py" -- "$@" 2>&1 \
            | grep -v -E "^(Blender [0-9]|Blender quit|Read blend|Warning: .*(add-on|addon)|$)|\| Read blend" ;
        exit "${PIPESTATUS[0]}" ;;
    build) exec python3 "$HERE/build.py" "$@" --rig "$RIG" ;;
    try) exec python3 "$HERE/try.py" "$@" --rig "$RIG" ;;
    editor) exec "$HERE/loop_editor.sh" "$RIG" ;;
    *) sed -n '2,10p' "$0"; exit 2 ;;
esac
