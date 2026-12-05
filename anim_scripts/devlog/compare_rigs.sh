#!/usr/bin/env bash
# Side-by-side wireframe videos of clips on two (or more) rig files, posed from one exported anim.txt, each with the work
# tool in its hand (render_clip_compare.py). dev_notes/tools.md, "Posing the v2 rig from clips in Blender".
#   anim_scripts/devlog/compare_rigs.sh <anim.txt> <out folder> <clip[:az:el]>,... <label>=<rig.blend>[@<anim.txt>] ...
# A rig given its own anim.txt (@) plays that bake instead (old body against new: each rig its own export), e.g.
#   old=Models/unused/pawnHumanRig_v1_body_2026-12-04.blend@Models/unused/chibi_v1_2026-12-04/anim.txt
# e.g.
#   anim_scripts/devlog/compare_rigs.sh "M3AT: Maru's 3D Animated Toons/Models/chibi/anim.txt" autotest-videos/cmp \
#       work_pickaxe:-40:12,read:40:15 current=Models/v2body.blend prototype=Models/unused/v2body_rolltotal.blend
# az: degrees round the figure, 0 from its front, + toward its left side; el: degrees down from level (default 30, 12);
# a fourth field, full (clip:az:el:full), frames the whole figure instead of from the hips up (knee clips).
# Writes <out>/<label>/<clip>_NNN.png (every frame), <out>/<clip>.mp4 at the clip's game speed looped twice and
# <out>/<clip>_slow.mp4 at a quarter of it, the rigs left to right in the order given. The rigs' anim.txt sits beside a
# rig.txt (for the scale). Clips not on the clock (strikes, draws) play as 1.5 s. Each rig renders in its own Blender,
# side by side; about 1 s a frame each.
set -euo pipefail
cd "$(dirname "$0")/../.."
BLENDER=/home/t/Programs/blender-5.2.3-linux-x64/blender
anim="$1"; out="$2"; clips="$3"; shift 3
mkdir -p "$out"
labels=()
for spec in "$@"; do
    label="${spec%%=*}"; blend="${spec#*=}"; labels+=("$label")
    ranim="$anim"; [[ "$blend" == *@* ]] && { ranim="${blend#*@}"; blend="${blend%%@*}"; }
    npz="$out/clips_$label.npz"
    [ "$npz" -nt "$ranim" ] || python3 anim_scripts/devlog/cache_anim.py "$ranim" "$npz"
    (
        IFS=, read -r -a list <<< "$clips"
        for c in "${list[@]}"; do
            IFS=: read -r clip az el whole <<< "$c"
            "$BLENDER" -b "$blend" --python anim_scripts/devlog/render_clip_compare.py -- "$npz" "$ranim" "$clip" "$out/$label" "${az:-30}" "${el:-12}" 1 ${whole:+"$whole"} 2>&1 \
                | grep -E "RENDERED|TOOL|Error" | sed "s/^/$label $clip: /"
        done
    ) &
done
wait
IFS=, read -r -a list <<< "$clips"
for c in "${list[@]}"; do
    clip="${c%%:*}"
    # the clip's frames a game second (its clip line in anim.txt), or 1.5 s for one not on the clock
    fps=$(awk -v c="$clip" '$1 == "clip" && $2 == c { print ($4 > 0 ? $3 / $4 : $3 / 1.5); exit }' "$anim")
    for speed in 1 4; do
        r=$(python3 -c "print(max(2.0, $fps / $speed))")
        inputs=(); filt=""; k=0
        for label in "${labels[@]}"; do
            inputs+=(-stream_loop 1 -framerate "$r" -i "$out/$label/${clip}_%03d.png")
            filt+="[$k:v]drawtext=text='$label':x=16:y=16:fontsize=30:fontcolor=black[v$k];"; k=$((k + 1))
        done
        for ((i = 0; i < k; i++)); do filt+="[v$i]"; done
        filt+="hstack=inputs=$k"
        [ "$k" -eq 1 ] && filt="[0:v]drawtext=text='${labels[0]}':x=16:y=16:fontsize=30:fontcolor=black"
        suffix=""; [ "$speed" = 4 ] && suffix=_slow
        name="$out/$clip$suffix.mp4"
        ffmpeg -v error -y "${inputs[@]}" -filter_complex "$filt" -c:v libx264 -crf 18 -pix_fmt yuv420p -r 30 "$name"
        echo "VIDEO $name"
    done
done
