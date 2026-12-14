#!/usr/bin/env bash
# Exports the rig (Models/v2body.blend, the main one since 2026-12-04: export_model.sh writes it into the mod) into a
# folder of its own, by default Models/unused/chibi_v2 (not shipped), to try a change before it goes into the mod. The
# game draws it in place of the installed chibi when started with M3AT_MODELS set to that folder (./autotest.sh passes
# it on), e.g.
#   ./export_v2.sh && M3AT_MODELS="$PWD/Models/unused/chibi_v2" ./autotest.sh ...
# Save the .blend in Blender first. Extra arguments go to export_frames.py (--fit, more garment files).
#   V2_GARMENTS=<folder of .glb>: the garments in place of Models/garments (a new loop-cut set).   OUT=<folder>: where it goes.
#   BLEND=<.blend>: another rig file in place of Models/v2body.blend (a body style's test file, anim_scripts/curvy/export_blend.py).
# --no-clips: skin, rig and garments only (half the time; <OUT> needs an anim.txt, e.g. the mod's, for the hide-edge pass;
#   to draw it with M3AT_MODELS, also copy in the mod's clip.txt and frames, cp -n, or the game keeps IsoRim's figures).
# --resume: after a stopped run into the same <OUT> with the same arguments, keeps the garments it had finished.
# The whole of Blender's output goes to <OUT>.log. dev_notes/body_v2.md, "In the game".
set -euo pipefail

# Blender started by another name, so the memory guard earlyoom (set to stop "blender" first when memory runs low, a
# stopped export losing ten minutes) takes other things first; it can still stop it as a last resort (2026-12-12).
BLENDER=/home/t/Programs/blender-5.2.3-linux-x64/blender-export
[ -e "$BLENDER" ] || ln -s blender "$BLENDER"
cd "$(dirname "$0")"
OUT="${OUT:-Models/unused/chibi_v2}"
V2_GARMENTS="${V2_GARMENTS:-Models/garments}"
BLEND="${BLEND:-Models/v2body.blend}"
mkdir -p "$OUT"

M3AT_GARMENTS="$V2_GARMENTS" "$BLENDER" -b "$BLEND" --python-exit-code 1 \
    --python anim_scripts/export_frames.py -- "$OUT" "$@" 2>&1 \
    | tee "$OUT.log" | grep -E "^(CLIP|SKIN|RIG|BURIED|GARMENT|STALE|SEAM|BODY_CUT|FIT|SOLID|SOLE|HEM|SHIELD|HIDE_EDGES|EXPORT|RESUME|WARNING)|Error|rror:"

# The body's texture places beside its skin.txt, for the modders' loop tool (anim_scripts/loop_garments/write_body_uv.py).
"$BLENDER" -b "$BLEND" --python-exit-code 1 --python anim_scripts/loop_garments/write_body_uv.py -- "$OUT" 2>&1 | grep -E "^BODY_UV|write_body_uv|Error|rror:" || true
