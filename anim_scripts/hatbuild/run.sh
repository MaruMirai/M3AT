#!/usr/bin/env bash
# Builds hats from their sprites outside the game, with the mod's own HatBuilder.cs, and writes each as an OBJ with its
# image, beside the chibi's body, to look at (render.py).
#   anim_scripts/hatbuild/run.sh <out folder> <name> <sprite prefix> [<name> <sprite prefix> ...]
# A sprite prefix names <prefix>_south.rgba, _east.rgba, _north.rgba (and _west.rgba), as anim_scripts/hair_sprites.py
# writes them (give it the texPath less _south.png). The head the sprites are fitted by is read by hair_sprites.py --head.
# Knobs (environment): M3AT_HAT_GRID (voxels along the longest side), M3AT_HAT_INSET (voxels), M3AT_HAT_ROUND (0 off),
# M3AT_HAT_TRIS. Built into ~/.cache/m3at-hatbuild and run from a folder of links to the game's install.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
GAME="$HOME/.local/share/Steam/steamapps/common/RimWorld"
WORK="$HOME/.cache/m3at-hatbuild"
CHIBI="$ROOT/M3AT: Maru's 3D Animated Toons/Models/chibi"
if [[ -n "${M3AT_CHIBI:-}" ]]; then CHIBI="$M3AT_CHIBI"; fi

if [[ $# -lt 3 ]]; then
    sed -n 2,8p "$0" >&2
    exit 2
fi
out=$(mkdir -p "$1" && realpath "$1"); shift
mkdir -p "$WORK"
dotnet build "$HERE/HatBuild.csproj" -nologo -v q -o "$WORK/bin" \
    -p:BaseIntermediateOutputPath="$WORK/obj/" -p:IntermediateOutputPath="$WORK/obj/" >"$WORK.log" 2>&1 \
    || { grep -E "error" "$WORK.log" | sort -u >&2; echo "hatbuild: the harness did not compile ($WORK.log)" >&2; exit 1; }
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
head="$WORK/head"
python3 "$ROOT/anim_scripts/hair_sprites.py" "$head" --head >/dev/null
args=()
while [[ $# -ge 2 ]]; do
    args+=("$1" "$(realpath -m "$2")")
    shift 2
done
cd "$run"
./RimWorld "$CHIBI" "$head" "$out" "${args[@]}"
