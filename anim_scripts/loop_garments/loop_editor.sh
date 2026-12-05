#!/bin/sh
# Opens the loop editor (loop_editor.py): loops.json's loops on the body in Blender, to move, add and place by hand with
# the cutter's hem and the cut garment shown live, then saved back to loops.json. Works from any folder:
#   anim_scripts/loop_garments/loop_editor.sh [rig .blend]       (default Models/v2body.blend)
# The cutter's settings come from the environment as loop_cut.py's do, so LOOP_SLIP=0 shows hems as the
# 2026-12-02 and 12-03 builds cut them (no slip cost).
B=/home/t/Programs/blender-5.2.3-linux-x64/blender
RIG=${1:+$(realpath "$1")}
cd "$(dirname "$0")/../.." || exit 1
exec "$B" "${RIG:-Models/v2body.blend}" --python anim_scripts/loop_garments/loop_editor.py
