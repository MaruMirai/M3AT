#!/usr/bin/env python3
"""One loop length for every animated pawn in a thumb_animate.py spec, so the whole picture loops seamlessly.

    python3 anim_scripts/thumb_loop.py <spec.json> <out spec.json> [--min 0.8] [--max 2.5] [--give 0.15]

For each take every pair of frames is compared (small copies, colour and coverage), so a span that ends where it began
(a stride, a swing, a burst) can be found. For each loop length D between --min and --max seconds (at --fps), each pawn
picks the start and span n (at least its "min_span" frames: a whole swing or burst, not a still stretch between
them; "give" its own speed allowance) of its frames that comes back closest to where it began, among spans whose playing speed
(n frames over D) is within --give of the speed the spec asks ("speed", "src_fps"). The D with the smallest summed
seam (each pawn's measured against its own typical frame-to-frame change, shorter D slightly preferred) is written as
"loop_frames", and each pawn's "loop": [first, span] and the speed it comes to.
"""
import argparse
import glob
import json
import os

import numpy as np
from PIL import Image


def small_frames(folder, lo, hi):
    files = sorted(glob.glob(os.path.join(folder, "*.png")))[lo:hi]
    out = []
    for f in files:
        im = Image.open(f).convert("RGBA")
        im = im.resize((max(8, im.width * 64 // im.height), 64), Image.BILINEAR)
        a = np.asarray(im).astype(np.float32) / 255
        out.append(np.concatenate([a[..., :3] * a[..., 3:], a[..., 3:]], axis=2).ravel())
    return np.stack(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--min", type=float, default=0.8)
    ap.add_argument("--max", type=float, default=2.5)
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--give", type=float, default=0.15)
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    base = os.path.dirname(os.path.abspath(a.spec))
    takes = []
    for p in spec["pawns"]:
        if "frames" not in p:
            takes.append(None)
            continue
        f = small_frames(os.path.join(base, p["frames"]), p.get("from", 0), p.get("to"))
        # Every pair's difference, mean absolute over pixels.
        d = np.stack([np.abs(f - f[i]).mean(axis=1) for i in range(len(f))])
        typical = np.mean(np.diag(d, 1)) + 1e-6   # one frame to the next, on average (a take that stands still between
        # strikes has a median of nothing)
        step = p.get("speed", 1.0) * p.get("src_fps", 30) / a.fps   # source frames an output frame
        takes.append((d, typical, step, p.get("min_span", 2), p.get("give", a.give)))
        print(p["frames"], len(f), "frames, typical change", round(float(typical), 4), "step", round(step, 3), flush=True)
    best = None
    for D in range(round(a.min * a.fps), round(a.max * a.fps) + 1):
        total, picks = 0.0, []
        for t in takes:
            if t is None:
                picks.append(None)
                continue
            d, typical, step, min_span, give = t
            N = len(d)
            choice = None
            for n in range(max(min_span, int(D * step * (1 - give))), int(D * step * (1 + give)) + 1):
                if n >= N:
                    break
                seams = np.array([d[i, i + n] for i in range(N - n)])
                i = int(seams.argmin())
                e = seams[i] / typical
                if choice is None or e < choice[0]:
                    choice = (e, i, n)
            if choice is None:
                total = None
                break
            total += choice[0]
            picks.append(choice)
        if total is None:
            continue
        score = total * (1 + 0.15 * D / (a.max * a.fps))
        if best is None or score < best[0]:
            best = (score, D, picks)
    score, D, picks = best
    spec["loop_frames"] = D
    for p, pick in zip(spec["pawns"], picks):
        if pick:
            e, i, n = pick
            p["loop"] = [i, n]
            p["loop_seam"] = round(float(e), 2)   # the jump at the seam, in that take's typical frame-to-frame changes
            p["loop_speed"] = round(n / D * a.fps / p.get("src_fps", 30), 3)
    json.dump(spec, open(a.out, "w"), indent=1)
    print("loop", D, "frames,", round(D / a.fps, 2), "s; seams", [p.get("loop_seam") for p in spec["pawns"]],
          "speeds", [p.get("loop_speed") for p in spec["pawns"]])


if __name__ == "__main__":
    main()
