#!/usr/bin/env bash
# Drops the chibi's ragdoll from every death fall, pushed every way at several strengths, as the game drops a body
# killed where it stood (Source/Ragdoll.cs, WalkFigures.RagdollOf), and writes the pose each comes to rest in as
# bone turns: corpse poses for walk.py (DEAD_DOLLS) to export as dead variants.
#   anim_scripts/deaddolls/run.sh <out.json> [--ways n] [--speeds a,b,...]
# Built into ~/.cache/m3at-deaddolls and run from a folder of links to the game's install (CLAUDE.md's harness).
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
GAME="$HOME/.local/share/Steam/steamapps/common/RimWorld"
WORK="$HOME/.cache/m3at-deaddolls"
CHIBI="$ROOT/M3AT: Maru's 3D Animated Toons/Models/chibi"
if [[ -n "${M3AT_CHIBI:-}" ]]; then CHIBI="$M3AT_CHIBI"; fi

if [[ $# -lt 1 ]]; then
    sed -n 2,6p "$0" >&2
    exit 2
fi
mkdir -p "$WORK"
dotnet build "$HERE/DeadDolls.csproj" -nologo -v q -o "$WORK/bin" \
    -p:BaseIntermediateOutputPath="$WORK/obj/" -p:IntermediateOutputPath="$WORK/obj/" >"$WORK.log" 2>&1 \
    || { grep -E "error" "$WORK.log" | sort -u >&2; echo "deaddolls: the harness did not compile ($WORK.log)" >&2; exit 1; }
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
out=$(realpath -m "$1")
shift
cd "$run"
./RimWorld "$CHIBI" "$out" "$@"
