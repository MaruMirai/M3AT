#!/usr/bin/env python3
"""An animated thumbnail layout: thumb_layouts.py's background and title with cut-out animations (cutout_frames.py --anim
frames folders) standing in it, each looping on its own.

    python3 anim_scripts/thumb_animate.py <spec.json> <out folder> [--seconds 4] [--fps 30]

The spec is thumb_layouts.py's, a pawn given "frames" (a folder of same-size RGBA frames) instead of "file", and "photo"
the height in pixels of the photos it was cut from (1440 for cutposes' stills, which "scale" is measured against; 1080 or
720 for cutanims), so a still and an animation taken from the same distance come out the same size. "from" and "to" keep only that
range of a take's frames (a reload at its start left out); "start" skips that
many frames into it; "speed" and "src_fps" (see main) (so the loops don't all begin together), "every" keeps every n-th output frame of a slow take...
Writes <name>.mp4 (H.264), <name>.webp (lossy), <name>_640.gif (half size, 15 fps), <name>_first.png and frames/.
"""
import argparse
import glob
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from thumb_layouts import H, W, background, title_of  # noqa: E402


def load_pawn(p, base):
    files = sorted(glob.glob(os.path.join(base, p["frames"], "*.png")))[p.get("from", 0):p.get("to")] if "frames" in p else [os.path.join(base, p["file"])]
    first = Image.open(files[0])
    k = p["scale"] * H / 1000 * 1440 / p.get("photo", 1440)
    size = (round(first.width * k), round(first.height * k))
    frames = []
    for f in files:
        im = Image.open(f).convert("RGBA")
        if p.get("flip"):
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        im = im.resize(size, Image.LANCZOS)
        a = im.getchannel("A")
        im = ImageEnhance.Brightness(im.convert("RGB")).enhance(p.get("bright", 1.1)).convert("RGBA")
        im.putalpha(a)
        frames.append(im)
    return frames


def blend_frames(a, b, f):
    """Two RGBA frames of one take mixed, f of the second, premultiplied so see-through edges mix as edges."""
    import numpy as np
    pa = np.asarray(a).astype(np.float32); pb = np.asarray(b).astype(np.float32)
    aa, ab = pa[..., 3:] / 255, pb[..., 3:] / 255
    alpha = aa * (1 - f) + ab * f
    col = (pa[..., :3] * aa * (1 - f) + pb[..., :3] * ab * f) / np.maximum(alpha, 1e-4)
    return Image.fromarray(np.dstack([np.clip(col, 0, 255), alpha * 255]).round().astype(np.uint8), "RGBA")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--seconds", type=float, default=4)
    ap.add_argument("--fps", type=float, default=30)
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    base = os.path.dirname(os.path.abspath(a.spec))
    name = os.path.splitext(os.path.basename(a.spec))[0]
    os.makedirs(os.path.join(a.out, "frames"), exist_ok=True)
    floor = spec.get("floor", 0.97) * H
    bg = background(spec.get("background", "purple")).convert("RGBA")
    pawns = []
    for p in sorted(spec["pawns"], key=lambda p: p.get("z", 0)):
        frames = load_pawn(p, base)
        w, h = frames[0].size
        x = round(p["x"] * W - w / 2)
        y = round(floor - h + p.get("lift", 0) * H)
        # The soft shadow under the feet, drawn once on the background (it doesn't move).
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([x + w * p.get("feet0", 0.2), y + h - H * 0.03, x + w * p.get("feet1", 0.8), y + h + H * 0.012],
                                   fill=(0, 0, 0, p.get("shade", 70)))
        bg.alpha_composite(sh.filter(ImageFilter.GaussianBlur(9)))
        # "speed" plays the take slower (below 1) or faster; "src_fps" is the take's own rate (60 for a take filmed a
        # frame a tick, M3AT_CUT_ANIM_EVERY=1, so a take slowed to half still has a new frame every output frame).
        step = p.get("speed", 1.0) * p.get("src_fps", 30) / a.fps
        pawns.append((frames, x, y, p.get("start", 0), step, p.get("loop")))
        print(p.get("frames", p.get("file")), len(frames), "frames", (w, h), flush=True)
    top = title_of(Image.new("RGBA", (W, H), (0, 0, 0, 0)), spec)
    if spec.get("title_behind"):   # (under the pawns: drawn once on the background)
        bg.alpha_composite(top)
        top = None
    # "loop_frames" (thumb_loop.py): the whole picture loops after that many frames, each pawn with a "loop" [first, span]
    # playing frames first .. first + span - 1 spread evenly over them (frame first + span looks like frame first).
    n = spec.get("loop_frames") or round(a.seconds * a.fps)
    paths = []
    for i in range(n):
        img = bg.copy()
        for frames, x, y, start, step, loop in pawns:
            if loop and spec.get("loop_frames"):
                # Between the take's frames when it plays a little faster or slower than filmed: the two nearest blended
                # (premultiplied), so the motion stays even. Taking the nearest frame skipped or repeated one now and then,
                # a visible jerk in a walk (2026-12-13). Off by default: Maru found the blend too much like motion blur; "blend": true turns it on.
                at = loop[0] + i * loop[1] / n
                k0 = int(at)
                f = at - k0
                im = frames[k0 % len(frames)]
                if spec.get("blend", False) and f > 0.02:
                    im = blend_frames(im, frames[(k0 + 1) % len(frames)], f)
            else:
                im = frames[(start + int(i * step)) % len(frames)]
            img.paste(im, (x, y), im) if x < 0 or y < 0 else img.alpha_composite(im, (x, y))
        if top is not None:
            img.alpha_composite(top)
        path = os.path.join(a.out, "frames", "f%04d.png" % i)
        img.convert("RGB").save(path)
        paths.append(path)
    Image.open(paths[0]).save(os.path.join(a.out, name + "_first.png"), optimize=True)
    pattern = os.path.join(a.out, "frames", "f%04d.png")
    run = lambda *args: subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True)
    run("-framerate", str(a.fps), "-i", pattern, "-c:v", "libx264", "-crf", "20", "-preset", "slow", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", os.path.join(a.out, name + ".mp4"))
    imgs = [Image.open(p) for p in paths]
    imgs[0].save(os.path.join(a.out, name + ".webp"), save_all=True, append_images=imgs[1:], duration=round(1000 / a.fps), loop=0, quality=82, method=4)
    run("-framerate", str(a.fps), "-i", pattern, "-vf",
        "fps=15,scale=640:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
        "-loop", "0", os.path.join(a.out, name + "_640.gif"))
    for f in (name + ".mp4", name + ".webp", name + "_640.gif"):
        print(f, os.path.getsize(os.path.join(a.out, f)) // 1024, "KB")


if __name__ == "__main__":
    main()
