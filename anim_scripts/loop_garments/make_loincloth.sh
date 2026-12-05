#!/bin/bash
# The v2 loincloth: high-cut briefs cut by the loop cutter (garments.json's LoinclothBriefs, top_only so a full build
# leaves it out: loin_waist, loin_leg), the two
# ragged flaps hung on by make_underwear.py (FLAP), its own UVs and the installed loincloth's hide image carried over
# (paint_cloth.py --kind wrap, carry_texture.py, swap_image.py), then the flaps weighted and the briefs left to the
# body's weights (reweight_loincloth.py; export_frames.py's part_weights).
#
#   anim_scripts/loop_garments/make_loincloth.sh <out folder> [<textured loincloth.glb to carry the image from; the followed old one by default>]
#
# Writes <out folder>/final/Loincloth.glb (and the steps beside it). Never writes Models/garments: copy it there by hand.
set -e
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
B=/home/t/Programs/blender-5.2.3-linux-x64/blender
RIG="${RIG:-$ROOT/Models/v2body.blend}"
W="$(realpath -m "$1")"
OLD="$(realpath "${2:-$ROOT/Models/unused/Loincloth_followed_v1_before_v2loop_2026-12-05.glb}")"   # the hide image: the old body's, followed onto v2
mkdir -p "$W"/{cut,briefs,flaps,paint,keep,final}
cd "$ROOT"
python3 anim_scripts/loop_garments/build.py "$W/cut" LoinclothBriefs --rig "$RIG" --no-paint | grep -E "LOOPCUT|WARN|FAILED|made" || true
cp "$W/cut/LoinclothBriefs.glb" "$W/briefs/Underwear.glb"   # make_underwear.py reads the loincloth's briefs as SOURCES' Underwear
"$B" -b "$RIG" --python anim_scripts/make_underwear.py -- "$W/flaps" Loincloth --over --from "$W/briefs" 2>&1 | grep -E "^UNDERWEAR Loinc|Error|Traceback"
cp "$W/flaps/Loincloth.glb" "$W/paint/Loincloth.glb"
"$B" -b "$RIG" --python anim_scripts/paint_cloth.py -- "$W/paint/Loincloth.glb" --keep "$W/keep" --kind wrap 2>&1 | grep -E "^PAINT|Error|Traceback"
"$B" -b --python anim_scripts/carry_texture.py -- "$W/paint/Loincloth.glb" "$OLD" "$W/carried.glb" 2>&1 | grep -E "^carry|Error|Traceback" | sort -u || true
python3 anim_scripts/v2_main/swap_image.py "$W/paint/Loincloth.glb" "$W/carried.png" "$W/textured.glb"
"$B" -b "$RIG" --python anim_scripts/reweight_loincloth.py -- "$W/textured.glb" "$W/final/Loincloth.glb" "$W/briefs/Underwear.glb" 2>&1 | grep -E "^REWEIGHT|Error|Traceback"
