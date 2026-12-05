#!/bin/bash
# The Cylinder armour (a player's kit armour on the 0.4 body) remade on the V2 body, in four steps, each saved:
#   anim_scripts/cylinder_armour/make_all.sh <garment_Cylinder.blend> <out folder>
# 1 base (plates moved onto V2's bones, the body copy swapped for V2's Body pushed out, hidden faces out),
# 2 + armholes (chest/back plates chamfered below the shoulder), 3 + neck (plates carved away from the head over the
# clips, above the shoulders), 4 + pauldrons on a half-turn bone (pauldron.L/R, Copy Rotation of upper_arm at 0.5).
# Check: REL=1 blender -b <file> --python clipcheck.py -- <out.json> 12   (skin/head inside plates over clip frames)
# Pictures: blender -b <file> --python render2.py -- <prefix> rest,idle@0,... front,q,back [ortho]  (NOBODY=1, MAGENTA=1)
set -e
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../.." && pwd)
B=/home/t/Programs/blender-5.2.3-linux-x64/blender
SRC=$(realpath "$1"); OUT=$(realpath -m "$2"); mkdir -p "$OUT"
NP='"no_push":["spine","spine.001","spine.002"],"erode":0'
ARM='"arm_clamp":{"plates":[4,5,7],"x_in":2.4,"z_low":17.0,"z_high":19.0}'
$B -b "$REPO/Models/v2body.blend" --python "$HERE/build.py" -- "$SRC" "$HERE/old_bones.json" "$OUT/cylinder_v2_1_base.blend" "{$NP}" 2>&1 | grep -E "UNDER|PLATES|SAVED|Error|Trace"
$B -b "$REPO/Models/v2body.blend" --python "$HERE/build.py" -- "$SRC" "$HERE/old_bones.json" "$OUT/cylinder_v2_2_armholes.blend" "{$NP,$ARM}" 2>&1 | grep -E "SHAPE|UNDER|SAVED|Error|Trace"
$B -b "$OUT/cylinder_v2_2_armholes.blend" --python "$HERE/carve.py" -- "$OUT/cylinder_v2_3_armholes_neck.blend" '{"plates":[4,5],"sources":["head"],"pct":85,"fall":0.5,"maxmove":2.5,"z_min":19.0}' 2>&1 | grep -E "CARVED|SAVED|Error|Trace"
$B -b "$OUT/cylinder_v2_3_armholes_neck.blend" --python "$HERE/carve.py" -- "$OUT/cylinder_v2_4_armholes_neck_pauldron.blend" '{"plates":[],"sources":[],"pauldron_half":0.5}' 2>&1 | grep -E "PAULD|SAVED|Error|Trace"
