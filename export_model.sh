#!/usr/bin/env bash
# Re-exports the chibi from the rig, Models/v2body.blend (the v2 body, its rig and helper bones, the clips baked on its own
# joints, the garments in Models/garments and the animal parts), into the mod's Models/chibi (MOD): skin.txt, anim.txt,
# rig.txt, the garments and the parts. Until 2026-12-04 the rig was Models/pawnHumanRig.blend (now
# Models/unused/pawnHumanRig_v1_body_2026-12-04.blend). Save the .blend in Blender first, then run: ./export_model.sh
# ./export_model.sh --fit also checks how far each garment sinks into the body in every frame (the FIT lines, a couple of
# minutes more): run it after changing a garment or the body. About 40 minutes (2026-12-11, with the gym clips); Blender's whole output goes to
# Models/unused/export_model.log. To try a change without touching the mod's folder: ./export_v2.sh (another folder).
set -euo pipefail

# Blender started by another name, so the memory guard earlyoom (set to stop "blender" first when memory runs low, a
# stopped export losing ten minutes) takes other things first; it can still stop it as a last resort (2026-12-12).
BLENDER=/home/t/Programs/blender-5.2.3-linux-x64/blender-export
[ -e "$BLENDER" ] || ln -s blender "$BLENDER"
cd "$(dirname "$0")"
MOD="M3AT: Maru's 3D Animated Toons"   # the mod as the game loads it; the rest of this folder is tools

"$BLENDER" -b Models/v2body.blend --python-exit-code 1 --python anim_scripts/export_frames.py -- "$MOD/Models/chibi" "$@" 2>&1 \
    | tee Models/unused/export_model.log \
    | grep -E "^(CLIP|SKIN|RIG|BURIED|GARMENT|STALE|SEAM|BODY_CUT|FIT|SOLID|SOLE|HEM|SHIELD|HIDE_EDGES|EXPORT|RESUME|WARNING)|Error|rror:"

# The body's texture places beside skin.txt, for the modders' loop tool (modding/m3at_loops.py), which builds the body from
# these files (anim_scripts/loop_garments/write_body_uv.py).
"$BLENDER" -b Models/v2body.blend --python-exit-code 1 --python anim_scripts/loop_garments/write_body_uv.py -- "$MOD/Models/chibi" 2>&1 | grep -E "^BODY_UV|write_body_uv|Error|rror:"
