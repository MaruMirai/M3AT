#!/bin/bash
# GIFs from the gifs autotest's frames (Source/AutoTestGifs.cs): each gif_<take>_<camera>/ folder of f0000.png... in a
# run's folder becomes <take>_<camera>.gif in the out folder, with a palette made for that take (ffmpeg palettegen), and
# the two cameras side by side as <take>_both.gif.
#
#   anim_scripts/gifs_from_frames.sh <run folder> <out folder> [width, default 640] [fps, default 20]
#
# The frames are 20 to a second of game time (AutoTestGifs.cs's GifEvery, 3 ticks), so they are always read at 20 and a
# lower fps drops frames to keep real speed (smaller files: 400 wide at 15 is about 3-4 MB a perspective take).
set -euo pipefail
run=$1
out=$2
width=${3:-640}
fps=${4:-20}
src=20
mkdir -p "$out"
for dir in "$run"/gif_*_persp "$run"/gif_*_iso; do
    [ -d "$dir" ] || continue
    name=$(basename "$dir")
    name=${name#gif_}
    ffmpeg -loglevel error -y -framerate "$src" -i "$dir/f%04d.png" \
        -vf "fps=$fps,scale=$width:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=200:stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a:diff_mode=rectangle" \
        -loop 0 "$out/$name.gif"
    echo "$out/$name.gif"
done
for persp in "$run"/gif_*_persp; do
    [ -d "$persp" ] || continue
    take=$(basename "$persp")
    take=${take#gif_}
    take=${take%_persp}
    iso="$run/gif_${take}_iso"
    [ -d "$iso" ] || continue
    half=$((width / 2 * 2))
    ffmpeg -loglevel error -y -framerate "$src" -i "$persp/f%04d.png" -framerate "$src" -i "$iso/f%04d.png" \
        -filter_complex "[0]fps=$fps,scale=$half:-1:flags=lanczos[l];[1]fps=$fps,scale=$half:-1:flags=lanczos[r];[l][r]hstack,split[a][b];[a]palettegen=max_colors=200:stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a:diff_mode=rectangle" \
        -loop 0 "$out/${take}_both.gif"
    echo "$out/${take}_both.gif"
done
