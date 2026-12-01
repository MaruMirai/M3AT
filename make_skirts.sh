#!/bin/bash
# Makes the skirts and dresses from Maru's hand-made skirts in Models/bases/skirts/ (each a closed skirt from a ring at the
# waist to the hem, saved without the rig): each weighted from make_duster.py's skirt of its length and written to
# Models/garments/ as its skirt, and with the dress top joined on as its dress (anim_scripts/reweight_skirt.py). Only the
# lengths named, or all: ./make_skirts.sh [mini|short|knee|midi|long ...]. Then ./export_model.sh takes them to the game.
# A sleeveless set too, from Models/bases/skirts/dresstop_sleeveless.glb (SleevelessDress...).
# The dress top is Models/bases/skirts/dresstop.glb if there (Maru's V neck, anim_scripts/extract_dress_top.py), else cut
# from the T-shirt's group along the ring.
# A new length is a skirt in Models/bases/skirts/ and a line below (and its names in export_frames.py's SKIRTS and
# DRESSES).
# For another body, all optional: RIG (the .blend, default Models/pawnHumanRig.blend), OUT (the folder written, default
# Models/garments), DRESS_TOP and SLEEVELESS_TOP (the tops, default Maru's in Models/bases/skirts/), LOOPS (the reference
# skirt's top cut by loops: make_duster.py --loops <top>). The loop-cut V2 set (anim_scripts/loop_garments):
#   RIG=Models/v2body.blend OUT=<folder> DRESS_TOP=<folder>/DressTopV.glb SLEEVELESS_TOP=<folder>/DressTopSleeveless.glb \
#   LOOPS=DressTop ./make_skirts.sh
set -e
cd "$(dirname "$0")"
BLENDER=/home/t/Programs/blender-5.2.3-linux-x64/blender
RIG=${RIG:-Models/pawnHumanRig.blend}
OUT=${OUT:-Models/garments}
DRESS_TOP=${DRESS_TOP:-Models/bases/skirts/dresstop.glb}
SLEEVELESS_TOP=${SLEEVELESS_TOP:-Models/bases/skirts/dresstop_sleeveless.glb}
loops=()
[ -n "$LOOPS" ] && loops=(--loops "$LOOPS")
mkdir -p "$OUT"
# length: master file, skirt garment, dress garment
declare -A master=([mini]=skirtmini [short]=skirt [knee]=skirtknee [midi]=skirtmidi [long]=skirtlong)
declare -A skirt=([mini]=SkirtMini [short]=Skirt [knee]=SkirtMedium [midi]=SkirtMidi [long]=SkirtLong)
declare -A dress=([mini]=DressMini [short]=DressShort [knee]=Dress [midi]=DressMidi [long]=DressLong)
declare -A sleeveless=([mini]=SleevelessDressMini [short]=SleevelessDressShort [knee]=SleevelessDress [midi]=SleevelessDressMidi [long]=SleevelessDressLong)
top=()
[ -f "$DRESS_TOP" ] && top=(--dress-top "$DRESS_TOP")
lengths=("$@")
[ ${#lengths[@]} -eq 0 ] && lengths=(mini short knee midi long)
for length in "${lengths[@]}"; do
    [ -z "${master[$length]}" ] && { echo "make_skirts.sh: no length $length" >&2; exit 1; }
    "$BLENDER" -b "$RIG" --python anim_scripts/reweight_skirt.py -- \
        "Models/bases/skirts/${master[$length]}.glb" "$OUT/${skirt[$length]}.glb" --name "${skirt[$length]}" \
        --dress "$OUT/${dress[$length]}.glb" --dress-name "${dress[$length]}" "${top[@]}" "${loops[@]}" 2>&1 \
        | grep -E "^(REFERENCE|SKIRT|DRESS|GLB)|Error|rror:|reweight_skirt" || true
    # The sleeveless dresses: the same skirt with Maru's sleeveless top (anim_scripts/extract_dress_top.py, out of
    # Models/unused/sleevelessdress.blend's Dress).
    if [ -f "$SLEEVELESS_TOP" ]; then
        "$BLENDER" -b "$RIG" --python anim_scripts/reweight_skirt.py -- \
            "Models/bases/skirts/${master[$length]}.glb" "$OUT/${skirt[$length]}.glb" --name "${skirt[$length]}" \
            --dress "$OUT/${sleeveless[$length]}.glb" --dress-name "${sleeveless[$length]}" \
            --dress-top "$SLEEVELESS_TOP" "${loops[@]}" 2>&1 | grep -E "^(DRESS)|Error|rror:|reweight_skirt" || true
    fi
done
# UVs of their own and a painted fabric texture (anim_scripts/paint_cloth.py: hems, folds, a waistband or binding),
# which the game also projects another mod's dress or skirt art into (Source/SpriteClothes.cs).
painted=()
for length in "${lengths[@]}"; do
    painted+=("$OUT/${skirt[$length]}.glb" "$OUT/${dress[$length]}.glb")
    [ -f "$SLEEVELESS_TOP" ] && painted+=("$OUT/${sleeveless[$length]}.glb")
done
"$BLENDER" -b "$RIG" --python anim_scripts/paint_cloth.py -- "${painted[@]}" --keep "" 2>&1 \
    | grep -E "^PAINT|Error|rror:" || true
