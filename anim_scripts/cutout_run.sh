#!/bin/bash
# Every cutposes / cutanims folder of an autotest run cut out (anim_scripts/cutout_frames.py), two at a time.
#   anim_scripts/cutout_run.sh <run folder> <out folder> [--shadow]
# Stills go to <out>/poses/<scene>/<moment>.png, animations to <out>/anims/<take>/ (frames/, .webp, .apng, .gif, _check.png).
run="$1"; out="$2"; shift 2
here="$(dirname "$0")"
mkdir -p "$out/poses" "$out/anims"
jobs=()
for d in "$run"/cutpose_*/ "$run"/cutanim_*/; do
    [ -d "$d" ] || continue
    name=$(basename "$d")
    if [[ $name == cutpose_* ]]; then
        python3 "$here/cutout_frames.py" "$d" --out "$out/poses/${name#cutpose_}" "$@" > "$out/poses/${name#cutpose_}.log" 2>&1 &
    else
        fps=$(awk '/^fps/{print $2}' "$d/take.txt" 2>/dev/null); fps=${fps:-30}
        python3 "$here/cutout_frames.py" "$d" --anim --fps "$fps" --name "${name#cutanim_}" --out "$out/anims/${name#cutanim_}" "$@" > "$out/anims/${name#cutanim_}.log" 2>&1 &
    fi
    # (two at a time: earlyoom kills Python first)
    while [ "$(jobs -rp | wc -l)" -ge 2 ]; do wait -n; done
done
wait
echo "done: $out"
