#!/usr/bin/env bash
# Checks the game's helper bones (Source/RigProgram.cs) against Blender posing the same rig: reference.py poses
# Models/v2body.blend (or RIG=) from clip frames of an export (default Models/unused/chibi_v2, export_v2.sh), then
# Main.cs runs RigProgram on the same input and reports how far apart they are, in cells, and how long a run takes.
#   anim_scripts/rigcheck/run.sh [export folder] [poses]
# Built into ~/.cache/m3at-rigcheck and run from a folder of links to the game's install (CLAUDE.md's harness).
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
GAME="$HOME/.local/share/Steam/steamapps/common/RimWorld"
WORK="$HOME/.cache/m3at-rigcheck"
BLENDER=/home/t/Programs/blender-5.2.3-linux-x64/blender
EXPORT=$(realpath "${1:-$ROOT/Models/unused/chibi_v2}")
POSES="${2:-300}"
RIG="${RIG:-$ROOT/Models/v2body.blend}"

mkdir -p "$WORK"
REF="$WORK/reference.txt"
"$BLENDER" -b "$RIG" --python-exit-code 1 --python "$HERE/reference.py" -- "$EXPORT" "$REF" "$POSES" \
    | grep -E "^RIGCHECK|Error|rror:" || true
dotnet build "$HERE/RigCheck.csproj" -nologo -v q -o "$WORK/bin" \
    -p:BaseIntermediateOutputPath="$WORK/obj/" -p:IntermediateOutputPath="$WORK/obj/" >"$WORK.log" 2>&1 \
    || { grep -E "error" "$WORK.log" | sort -u >&2; echo "rigcheck: the harness did not compile ($WORK.log)" >&2; exit 1; }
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
cd "$run"
./RimWorld "$EXPORT" "$REF"
