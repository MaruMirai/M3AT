#!/usr/bin/env bash
# Builds the hull (HairBuilder.cs, outside the game) of every style in a list from styles.py, for the hair kit:
#   anim_scripts/hair_kit/build_hulls.sh <styles.tsv> <out folder> [grep pattern]
# Each style is named <source>__<defName> (two mods may both have a "Hair1"). Writes <out>/frame.txt, each style's
# .full.txt (the uncut hull the kit is fitted to), .txt/.png (the cut build, as the game draws it now, to compare) and
# sprites/<name>_{south,east,north}.rgba. Styles whose sprites can't be read are listed in <out>/failed.txt.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
WORK="$HOME/.cache/m3at-hairbuild"
CHIBI="$ROOT/M3AT: Maru's 3D Animated Toons/Models/chibi"
[[ -n "${M3AT_CHIBI:-}" ]] && CHIBI="$M3AT_CHIBI"
list=$1; out=$(realpath -m "$2"); pat=${3:-.}
mkdir -p "$out/sprites"
: > "$out/failed.txt"
# Compile the harness (and set up its run folder) with run.sh on one vanilla style.
M3AT_FRAME=1 "$ROOT/anim_scripts/hairbuild/run.sh" "$out/_warm" Bob >/dev/null 2>&1 || { echo "build_hulls: the harness did not run" >&2; exit 1; }
cp "$out/_warm/frame.txt" "$out/frame.txt"
cp "$WORK/sprites/head_"*.rgba "$out/sprites/"
pairs=()
while IFS=$'\t' read -r src name def tex base; do
    [[ "$base" == "-" ]] && continue
    echo "$src $name $def $tex" | grep -qiE -- "$pat" || continue
    id=$(echo "${src}__${def}" | tr -c 'A-Za-z0-9_.\n-' '_')
    prefix="$out/sprites/$id"
    if [[ "$base" == zip:* ]]; then arg=${base#zip:}; else arg=$base; fi
    if python3 "$ROOT/anim_scripts/hair_sprites.py" "$prefix" "$arg" >/dev/null 2>&1; then
        pairs+=("$id" "$prefix")
    else
        echo "$id $arg" >> "$out/failed.txt"
    fi
done < "$list"
echo "build_hulls: ${#pairs[@]} / 2 styles read" >&2
cd "$WORK/run"
# In batches, so one failure doesn't lose the rest.
for ((i = 0; i < ${#pairs[@]}; i += 40)); do
    ./RimWorld "$CHIBI" "$out/sprites/head" "$out" "${pairs[@]:i:40}" 2>&1 | grep -E "^BUILD|failed" | grep -v " triangles in " || true
done
ls "$out"/*.full.txt 2>/dev/null | wc -l | xargs echo "build_hulls: hulls written:" >&2
