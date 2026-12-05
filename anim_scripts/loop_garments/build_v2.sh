#!/bin/sh
# Builds every garment in garments.json on the V2 body into one folder (default Models/unused/v2_loop_garments, not
# Models/garments), with the .blend of the loop-cut ones on the rig (garments.blend), by build.py: the body-faced
# garments (loop_cut.py), the coats (make_duster.py --spec), and the skirts and dresses from Maru's masters
# (reweight_skirt.py on the loop-cut dress tops, then paint_cloth.py). Run from the repository's root:
# anim_scripts/loop_garments/build_v2.sh [out folder]. RIG=<.blend> builds on another body: check the garments (qa.py)
# on the body they were built on, as they carry its keys.
set -e
RIG=${RIG:-Models/v2body.blend}
O=${1:-Models/unused/v2_loop_garments}
exec python3 "$(dirname "$0")/build.py" "$O" --rig "$RIG" --blend
