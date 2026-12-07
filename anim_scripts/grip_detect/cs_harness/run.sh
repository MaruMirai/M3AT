#!/usr/bin/env bash
# Runs Source/ModelGripFinder.cs outside the game on a gripsheet and compares its spots with model_detect.py's.
#   anim_scripts/grip_detect/cs_harness/run.sh [grip_review.json]   (default: autotest-latest's, as model_detect.py)
# Built into ~/.cache/m3at-gripfinder (never the mod's own build) and run from a folder of links to the game's install.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
GAME="$HOME/.local/share/Steam/steamapps/common/RimWorld"
WORK="$HOME/.cache/m3at-gripfinder"
SRC=$(realpath "${1:-$ROOT/autotest-latest/grip_review.json}")
ANCHORS="$ROOT/M3AT: Maru's 3D Animated Toons/Models/weapon_anchors.txt"
mkdir -p "$WORK"
dotnet build "$HERE/GripFinder.csproj" -nologo -v q -o "$WORK/bin" \
    -p:BaseIntermediateOutputPath="$WORK/obj/" -p:IntermediateOutputPath="$WORK/obj/" >"$WORK.log" 2>&1 \
    || { grep -E "error" "$WORK.log" | sort -u >&2; echo "gripfinder: the harness did not compile ($WORK.log)" >&2; exit 1; }
run="$WORK/run"
if [[ ! -e "$run/RimWorld.runtimeconfig.json" ]]; then
    mkdir -p "$run"
    for f in "$GAME"/*; do
        name=$(basename "$f")
        [[ "$name" == RimWorld.dll || "$name" == RimWorld ]] && continue
        ln -sfn "$f" "$run/$name"
    done
    cp "$GAME/RimWorld" "$run/RimWorld"
fi
cp "$WORK/bin/RimWorld.dll" "$run/RimWorld.dll"
(cd "$run" && ./RimWorld "$SRC" "$ANCHORS" "$WORK/cs_spots.txt")
python3 "$HERE/compare.py" "$SRC" "$WORK/cs_spots.txt"
