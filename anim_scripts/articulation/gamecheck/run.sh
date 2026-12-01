#!/usr/bin/env bash
# Compiles the skinning variants with the game's shader compiler and times the helper bones' maths, outside the game.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../../.." && pwd); GAME="$HOME/.local/share/Steam/steamapps/common/RimWorld"
WORK="$HOME/.cache/m3at-gamecheck"; mkdir -p "$WORK/run" "$WORK/glsl"
python3 "$HERE/variants.py" "$WORK/glsl"
dotnet build "$HERE/GameCheck.csproj" -nologo -v q -o "$WORK/bin" -p:BaseIntermediateOutputPath="$WORK/obj/" -p:IntermediateOutputPath="$WORK/obj/" >"$WORK/build.log" 2>&1 \
    || { grep -E "error" "$WORK/build.log" | sort -u >&2; exit 1; }
for f in "$GAME"/*; do n=$(basename "$f"); [[ "$n" == RimWorld.dll || "$n" == RimWorld ]] || ln -sfn "$f" "$WORK/run/$n"; done
cp "$GAME/RimWorld" "$WORK/run/RimWorld"; cp "$WORK/bin/RimWorld.dll" "$WORK/run/RimWorld.dll"
cd "$WORK/run" && ./RimWorld "$WORK/glsl" "$ROOT/M3AT: Maru's 3D Animated Toons/Shaders/MarusSmooth.frag.glsl"
