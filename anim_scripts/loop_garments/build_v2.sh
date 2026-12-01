#!/bin/sh
# Builds every loop-cut garment on the V2 body into one folder (default Models/unused/v2_loop_garments, not
# Models/garments): the body-faced garments (loop_cut.py, garments.json), the coats (make_duster.py --loops DusterTop),
# the dress tops, and the skirts and dresses from Maru's masters (make_skirts.sh with the loop-cut tops). Run from the
# repository's root: anim_scripts/loop_garments/build_v2.sh [out folder]. RIG=<.blend> builds on another body: check the
# garments (qa.py) on the body they were built on, as they carry its keys (built on v2body.blend before its key fix,
# Male's sleeve showed skin on the fixed one).
set -e
B=/home/t/Programs/blender-5.2.3-linux-x64/blender
RIG=${RIG:-Models/v2body.blend}
O=${1:-Models/unused/v2_loop_garments}
mkdir -p "$O/bases"
"$B" -b "$RIG" --python anim_scripts/loop_garments/loop_cut.py -- "$O" --blend "$O/v2_loop_garments.blend" 2>&1 \
    | grep -E "^LOOPCUT|LEAK|EASED|PATH|RINGS|SEEDS|UNPLANNED|Error|Traceback" || true
mv "$O/DressTopV.glb" "$O/DressTopSleeveless.glb" "$O/bases/"
for a in "Duster --loops DusterTop" "Robe --robe --loops DusterTop" "Burka --burka --loops DusterTop" \
         "LabCoat --labcoat --loops DusterTop"; do
    set -- $a
    n=$1; shift
    "$B" -b "$RIG" --python anim_scripts/make_duster.py -- "$O/$n.glb" "$@" 2>&1 | grep -E "^[A-Z]+ \+x|Error|make_duster.py:" || true
done
RIG=$RIG OUT=$O DRESS_TOP=$O/bases/DressTopV.glb SLEEVELESS_TOP=$O/bases/DressTopSleeveless.glb LOOPS=DressTop \
    ./make_skirts.sh 2>&1 | grep -E "^(SKIRT|DRESS) |Error|rror:" || true
