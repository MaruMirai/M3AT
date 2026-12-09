#!/bin/bash
# Rebuilds the key and renders: look_run.sh <out prefix> [key=value ...]  (default Stylized=1 ShrinkHead=0.8)
set -e
cd "$(dirname "$0")/../.."
B=/home/t/Programs/blender-5.2.3-linux-x64/blender; OUT=$1; shift
ARGS=${@:-Stylized=1 ShrinkHead=0.8}
python3 anim_scripts/stylized/build_key.py > /dev/null
$B -b Models/unused/v2body_stylized_2026-12-08_cut.blend --python anim_scripts/stylized/add_keys.py -- $OUT.blend 2>&1 | grep -i "error" || true
$B -b $OUT.blend --python anim_scripts/stylized/look.py -- $OUT $ARGS _foot=2.6 2>&1 | grep -i "error" || true
python3 anim_scripts/stylized/sheet.py $OUT ${OUT}_sheet.png front side three
python3 anim_scripts/stylized/sheet.py $OUT ${OUT}_feet.png foot_side foot_three foot_under foot_front
