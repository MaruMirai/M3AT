#!/usr/bin/env python3
"""An example thumbnail from the cut-out library (cutout_library.py): a still PNG and a seamless animated loop.

    python3 anim_scripts/thumb_library_layout.py <layout.json> <out folder>

layout.json: thumb_layouts.py's spec, each pawn naming a library entry instead of a file:
    {"library": "<library folder>", "background": "dusk", "title": "left", ...,
     "pawns": [{"take": "swing", "body": "stylized", "x": 0.3, "scale": 1.0, "z": 1, "flip": false, "still": "loop"}, ...]}
Every take's loop is already seamless on its own, so one length D (frames at 30 a second, 1.5-4 s) is picked for the
whole picture so that each take plays a whole number of its loops in it at a speed nearest its own (worst speed change
across the pawns smallest); each then plays k loops, wrapping (thumb_animate.py's "loop" with "loop_frames"). The still
uses each take's _still.png (or, with "still": "loop", the loop's first frame, so the still matches the animation's).
Writes <name>.png (still, optimised; under Steam's 1 MB), and thumb_animate.py's <name>.mp4/.webp/_640.gif, plus a
Steam-sized GIF (<name>_steam.gif: 10 fps, the widest of 720-480 and 64-32 colours under 1 MB), the specs used beside them.
"""
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    layout_path, out = sys.argv[1], sys.argv[2]
    lay = json.load(open(layout_path))
    name = os.path.splitext(os.path.basename(layout_path))[0]
    lib = os.path.abspath(lay["library"])
    os.makedirs(out, exist_ok=True)
    loops = []
    for p in lay["pawns"]:
        d = os.path.join(lib, p["take"], p["body"])
        p["_n"] = len(glob.glob(os.path.join(d, "loop", "*.png")))
        loops.append(p["_n"])
    best = None
    for D in range(30, round(lay.get("max_seconds", 4.0) * 30) + 1):   # ("max_seconds": a short loop, a better GIF)
        worst = 0
        for L in loops:
            k = max(1, round(D / L))
            worst = max(worst, abs(k * L / D - 1))
        if best is None or worst < best[0] - 1e-9:
            best = (worst, D)
    worst, D = best
    anim = {k: v for k, v in lay.items() if k not in ("pawns", "library")}
    still = dict(anim)
    anim["loop_frames"] = D
    anim["pawns"], still["pawns"] = [], []
    for p in lay["pawns"]:
        d = os.path.join(lib, p["take"], p["body"])
        k = max(1, round(D / p["_n"]))
        common = {key: v for key, v in p.items() if key not in ("take", "body", "still", "_n")}
        anim["pawns"].append(dict(common, frames=os.path.join(d, "loop"), photo=1080, loop=[p.get("start", 0), k * p["_n"]]))
        sfile = os.path.join(d, "loop", "f0000.png") if p.get("still") == "loop" else glob.glob(os.path.join(d, "*_still.png"))[0]
        # (the still's crop is tight; its size is kept relative by scale against the 1080 photo it came from)
        still["pawns"].append(dict(common, file=sfile, scale=p.get("scale", 1.0) * 1440 / 1080))
    print(name, "loop", D, "frames,", round(D / 30, 2), "s; worst speed change", round(worst * 100), "%")
    aspec = os.path.join(out, name + ".json")
    sspec = os.path.join(out, name + "_still.json")
    json.dump(anim, open(aspec, "w"), indent=1)
    json.dump(still, open(sspec, "w"), indent=1)
    subprocess.run([sys.executable, os.path.join(HERE, "thumb_layouts.py"), sspec, os.path.join(out, name + ".png")], check=True)
    png = os.path.join(out, name + ".png")
    if os.environ.get("STILL_ONLY"):   # (placing pawns: the still alone, quick)
        return
    if os.path.getsize(png) > 1000 * 1024:   # (Steam's limit: a JPEG copy then)
        from PIL import Image
        Image.open(png).convert("RGB").save(os.path.join(out, name + ".jpg"), quality=92)
    subprocess.run([sys.executable, os.path.join(HERE, "thumb_animate.py"), aspec, out], check=True)
    gif = os.path.join(out, name + "_steam.gif")
    for width, colours in ((960, 128), (800, 128), (800, 96), (720, 96), (720, 64), (640, 64), (640, 48), (560, 48), (480, 48), (480, 32)):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", "30", "-i", os.path.join(out, "frames", "f%04d.png"), "-vf",
                        f"fps=10,scale={width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors={colours}:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                        "-loop", "0", gif], check=True)
        if os.path.getsize(gif) < 1000 * 1024:   # (Steam's 1 MB for a preview image)
            print("  steam gif", width, "wide,", colours, "colours")
            break
    for f in sorted(glob.glob(os.path.join(out, name + "*"))):
        if not os.path.isdir(f):
            print(" ", os.path.basename(f), os.path.getsize(f) // 1024, "KB")
    for f in glob.glob(os.path.join(out, "frames", "*.png")):
        os.remove(f)


if __name__ == "__main__":
    main()
