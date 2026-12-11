#!/usr/bin/env bash
# The hair kit over every installed hairstyle (or those matching a pattern), with contact sheets to judge it by:
#   anim_scripts/hair_kit/run_all.sh <work folder> [grep pattern] [--rebuild]
# <work>/styles.tsv (styles.py), <work>/hulls (build_hulls.sh: the builder's hulls and sprites; kept between runs
# unless --rebuild), <work>/kit (kit.py, 10 at once), <work>/sheets (compare.py).
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
work=$(realpath -m "$1"); pat=${2:-.}
mkdir -p "$work"
python3 "$HERE/styles.py" "$work/styles.tsv"
if [[ " $* " == *" --rebuild "* || ! -e "$work/hulls/frame.txt" ]]; then
    "$HERE/build_hulls.sh" "$work/styles.tsv" "$work/hulls" "$pat"
fi
mkdir -p "$work/kit"
ls "$work/hulls" | sed -n 's/\.full\.txt$//p' | grep -iE -- "$pat" \
    | xargs -P 10 -n 4 python3 "$HERE/kit.py" "$work/hulls" "$work/kit" 2>&1 | grep -v "^KIT" || true
rm -rf "$work/sheets/rows"
python3 "$HERE/compare.py" "$work/hulls" "$work/kit" "$work/sheets"
