#!/usr/bin/env bash
# Re-bakes only the clips named from the rig, Models/v2body.blend, and puts them into the mod's Models/chibi/anim.txt in
# place of the ones there, every other clip and line kept as it was (export_frames.py --only-clips). Minutes, not
# ./export_model.sh's 40, and it ships nothing else walk.py holds (other sessions' unfinished work too). Save the .blend
# in Blender first, then:
#   ./export_clips.sh carried_bridal
#   ./export_clips.sh 'work_axe,carried_*'      (comma-separated; shell wildcards, quoted)
# OUT=<folder> puts them into that folder's anim.txt instead (a side export's). The anim.txt before is kept in
# Models/unused (anim_before_only_<time>.txt); the ONLY lines say how far each clip moved, and which other lines walk.py
# would now write otherwise (those need a full export). Blender's whole output goes to Models/unused/export_clips.log.
set -euo pipefail

# Blender started by another name, so the memory guard earlyoom (set to stop "blender" first when memory runs low, a
# stopped export losing ten minutes) takes other things first; it can still stop it as a last resort (2026-12-12).
BLENDER=/home/t/Programs/blender-5.2.3-linux-x64/blender-export
[ -e "$BLENDER" ] || ln -s blender "$BLENDER"
cd "$(dirname "$0")"
MOD="M3AT: Maru's 3D Animated Toons"
OUT="${OUT:-$MOD/Models/chibi}"
[ $# -ge 1 ] || { echo "usage: $0 clip[,clip...]" >&2; exit 2; }

"$BLENDER" -b Models/v2body.blend --python-exit-code 1 --python anim_scripts/export_frames.py -- "$OUT" --only-clips "$1" 2>&1 \
    | tee Models/unused/export_clips.log \
    | grep -E "^(ONLY|CLIP|HIDE_EDGES|WARNING)|Error|rror:"
