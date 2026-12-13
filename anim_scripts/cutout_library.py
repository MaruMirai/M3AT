#!/usr/bin/env python3
"""One cutanims take cut out as a library entry for the thumbnail: its seamless loop, a still, and checks.

    python3 anim_scripts/cutout_library.py <run>/cutanim_<take> <library folder> <body> [--min 1.0] [--max 3.0]
        [--span frames] [--fps 30] [--from frame]

Writes <library>/<take>/<body>/:
  loop/f0000.png...    the loop's frames, transparent, cropped to one box round them all (full size)
  <take>_<body>.webp   the loop, lossless animated WebP (full size); .apng the same
  <take>_<body>_half.webp   half size, for the picking page
  <take>_<body>_still.png   one frame (the one whose outline spreads widest: mid-stride, mid-swing), transparent
  <take>_<body>_check.png   the seam (last frame, first, second) and two more, over pink and dark, for fringes and jumps
  info.json            loop start and length in the take, seam (in the take's typical frame-to-frame change), sizes

The loop is found before any cutting, on small copies of the photos (the "with" picture where it differs from the one
without the pawn), so only the loop's frames are cut out at full size (cutout_frames.cut, about 5 s a 1920x1080 frame).
Seams are measured as thumb_loop.py does: every pair of frames compared, a span that comes back to where it began, at
least --span frames long (default a second: a sword's strikes come every two), shorter loops a little preferred.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cutout_frames as cf  # noqa: E402

LOUD = (255, 0, 200)
DARK = (34, 34, 40)


def small_features(folder, tags, reduce=4, height=64):
    """Each frame as a small vector: the pawn's pixels (where with and without differ) in one box round them all."""
    masks, colours = [], []
    for t in tags:
        a = np.asarray(Image.open(os.path.join(folder, t + "_with.png")).convert("RGB").reduce(reduce)).astype(np.float32)
        b = np.asarray(Image.open(os.path.join(folder, t + "_wo0.png")).convert("RGB").reduce(reduce)).astype(np.float32)
        m = np.abs(a - b).max(axis=2) > 12
        masks.append(m)
        colours.append(a)
    union = np.zeros_like(masks[0])
    for m in masks:
        union |= m
    ys, xs = np.nonzero(union)
    if len(ys) == 0:
        return None, None
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    w = max(8, round((x1 - x0) * height / (y1 - y0)))
    feats = []
    for m, c in zip(masks, colours):
        im = np.concatenate([c[y0:y1, x0:x1] / 255 * m[y0:y1, x0:x1, None], m[y0:y1, x0:x1, None].astype(np.float32)], axis=2)
        small = np.asarray(Image.fromarray((im * 255).astype(np.uint8), "RGBA").resize((w, height), Image.BILINEAR)).astype(np.float32) / 255
        feats.append(small.ravel())
    return np.stack(feats), (x0 * reduce, y0 * reduce, x1 * reduce, y1 * reduce)


def find_loop(f, lo, hi, span):
    d = np.stack([np.abs(f - f[i]).mean(axis=1) for i in range(len(f))])
    typical = float(np.mean(np.diag(d, 1))) + 1e-6
    best = None
    N = len(f)
    for n in range(max(span, lo), min(hi, N - 1) + 1):
        seams = np.array([d[i, i + n] for i in range(N - n)])
        i = int(seams.argmin())
        e = seams[i] / typical
        score = e * (1 + 0.15 * n / hi)
        if best is None or score < best[0]:
            best = (score, e, i, n)
    if best is None:   # (a take shorter than the shortest loop: all of it)
        return 0, N, float(d[0, N - 1] / typical), typical
    return best[2], best[3], float(best[1]), typical


def sheet(images, out):
    """Frames side by side over pink (top) and dark (bottom)."""
    w = sum(im.width for im in images) + 8 * (len(images) - 1)
    h = max(im.height for im in images)
    s = Image.new("RGB", (w, 2 * h), LOUD)
    s.paste(Image.new("RGB", (w, h), DARK), (0, h))
    x = 0
    for im in images:
        s.paste(im, (x, h - im.height), im)
        s.paste(im, (x, 2 * h - im.height), im)
        x += im.width + 8
    s.save(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("take")
    ap.add_argument("library")
    ap.add_argument("body")
    ap.add_argument("--min", type=float, default=1.0)
    ap.add_argument("--max", type=float, default=3.0)
    ap.add_argument("--span", type=int, default=0)
    ap.add_argument("--fps", type=float, default=0)
    ap.add_argument("--from", dest="start", type=int, default=0)
    ap.add_argument("--name")
    ap.add_argument("--loop", type=int, nargs=2, metavar=("FIRST", "FRAMES"), help="this loop, not the one found (e.g. one strike, for a short loop)")
    ap.add_argument("--specks", type=int, default=-1, help="px: keep only the figure's piece and what is within this of it (a detached muzzle flash off; -1 keeps all)")
    ap.add_argument("--glow", type=float, default=0, help="keep light added apart from the figure (a muzzle flash) as a see-through glow, its opacity the light added times this (1: as in the game)")
    ap.add_argument("--blend", type=int, default=0, help="frames of crossfade: that many frames after the loop's end are cut too and faded into its first ones, for a gesture whose two ends never quite match (a mouth mid-word)")
    ap.add_argument("--keep-pops", action="store_true", help="leave single-frame pops (a pose there for one frame) in")
    ap.add_argument("--oneshot", type=int, default=0, help="no loop: the first this many frames (from --from) as they come")
    a = ap.parse_args()
    folder = a.take.rstrip("/")
    name = a.name or os.path.basename(folder).replace("cutanim_", "")
    fps = a.fps
    if not fps:
        try:
            fps = float([l.split()[1] for l in open(os.path.join(folder, "take.txt")) if l.startswith("fps")][0])
        except (OSError, IndexError):
            fps = 30
    tags = cf.tags_in(folder, None)[a.start:]
    if len(tags) < 4:
        sys.exit("too few frames in " + folder)
    out = os.path.join(a.library, name, a.body)
    os.makedirs(os.path.join(out, "loop"), exist_ok=True)
    for old in glob.glob(os.path.join(out, "loop", "*.png")):
        os.remove(old)
    feats, _ = small_features(folder, tags)
    if feats is None:
        sys.exit("nothing changed in " + folder + " (the subject was never drawn)")
    span = a.span or round(fps * a.min)
    if a.loop:
        first, n = a.loop
        first -= a.start
        d = np.stack([np.abs(feats - feats[i]).mean(axis=1) for i in range(len(feats))])
        seam = float(d[first, first + n] / (np.mean(np.diag(d, 1)) + 1e-6)) if first + n < len(feats) else -1.0
    elif a.oneshot:   # (a throw, a fall: played once, not a loop)
        first, n, seam = 0, min(a.oneshot, len(tags)), -1.0
    else:
        # (with --blend, the loop must leave that many frames after it in the take, to fade in)
        first, n, seam, typical = find_loop(feats[:len(feats) - a.blend] if a.blend else feats, round(a.min * fps), round(a.max * fps), span)
    print(name, a.body, "loop", first, n, "frames,", round(n / fps, 2), "s, seam", round(seam, 2), flush=True)
    # Cut the loop's frames (a frame at a time, kept whole until the box is known).
    cuts, boxes = [], []
    tmpdir = os.path.join(out, ".full")
    os.makedirs(tmpdir, exist_ok=True)
    extra = min(a.blend, max(0, len(tags) - first - n))
    for k, t in enumerate(tags[first:first + n + extra]):
        rgba = cf.cut(os.path.join(folder, t + "_with.png"), sorted(glob.glob(os.path.join(folder, t + "_wo*.png"))))
        if (rgba[..., 3] > 0).sum() < 50:
            print("  frame", t, "empty", flush=True)
            continue
        boxes.append(cf.bbox(rgba, 12))
        p = os.path.join(tmpdir, "%04d.png" % k)
        cf.to_image(rgba).save(p)
        cuts.append(p)
    x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes); y1 = max(b[3] for b in boxes)
    images = []
    for k, p in enumerate(cuts):
        im = Image.open(p).crop((x0, y0, x1, y1))
        im.load()
        os.remove(p)
        if a.specks >= 0:
            # (--specks R: only the figure's own piece and what lies within R px of it kept: M3AT's muzzle flash, drawn with
            # the pawn in the main view, comes out as a greenish blob off the gun, a glow added over the green carpet that
            # can't be unmixed from it, 2026-12-13)
            px = np.asarray(im).copy()
            keep = cf.largest_and_near(px[..., 3] > 0, a.specks)
            px[..., 3] = np.where(keep, px[..., 3], 0)
            im = Image.fromarray(px, "RGBA")
        if a.glow > 0:
            # (--glow G, 2026-12-13: what lies apart from the figure and only adds light, M3AT's muzzle flash, kept as a
            # see-through glow: its colour the light it added (with minus without), its opacity that amount times G. Unmixed
            # from the carpet as a solid it came out a greenish blob.)
            t = tags[first + int(os.path.basename(p)[:4])]
            A = np.asarray(Image.open(os.path.join(folder, t + "_with.png")).convert("RGB").crop((x0, y0, x1, y1))).astype(np.float32)
            B = np.asarray(Image.open(os.path.join(folder, t + "_wo0.png")).convert("RGB").crop((x0, y0, x1, y1))).astype(np.float32)
            changed = np.abs(A - B).max(axis=2) > 9
            body = cf.largest_and_near(changed, 2)
            apart = changed & ~body
            if apart.any():
                added = np.clip(A - B, 0, None)
                most = added.max(axis=2)
                glow = cf.grow(apart, 10) & ~cf.grow(body, 1) & (most > 2)
                px = np.asarray(im).copy()
                rgb = added / np.maximum(most, 1)[..., None] * 255
                alpha = np.clip(most * a.glow, 0, 255)
                px[glow, :3] = rgb[glow].round().astype(np.uint8)
                px[glow, 3] = np.maximum(px[glow, 3], alpha[glow].round().astype(np.uint8))
                im = Image.fromarray(px, "RGBA")
                print("  glow kept in frame", k, int(glow.sum()), "px", flush=True)
        if k < n:
            im.save(os.path.join(out, "loop", "f%04d.png" % k))
        images.append(im)
    os.rmdir(tmpdir)
    # Crossfade (2026-12-12): the frames after the loop's end carry on from its last frame, so the first ones are faded
    # from those (frame n + j) into their own (frame j) over the blend: the end then flows into the start. Premultiplied,
    # so the see-through edges blend as edges.
    if extra and len(images) > n:
        tail = images[n:]
        images = images[:n]
        for j, later in enumerate(tail):
            w = (j + 1) / (len(tail) + 1)   # share of the loop's own frame
            pa = np.asarray(later).astype(np.float32); pb = np.asarray(images[j]).astype(np.float32)
            aa, ab = pa[..., 3:] / 255, pb[..., 3:] / 255
            alpha = aa * (1 - w) + ab * w
            col = (pa[..., :3] * aa * (1 - w) + pb[..., :3] * ab * w) / np.maximum(alpha, 1e-4)
            images[j] = Image.fromarray(np.dstack([np.clip(col, 0, 255), alpha * 255]).round().astype(np.uint8), "RGBA")
            images[j].save(os.path.join(out, "loop", "f%04d.png" % j))
        print("  crossfaded the first", len(tail), "frames from the ones after the loop", flush=True)
    # Pops (2026-12-11): a run of 1-3 frames that leaves a pose and comes straight back to it (the frames either side
    # agree, the ones between don't) is the game's pose snapping for a tick or two and back (seen before pistol shots),
    # not motion: those frames are replaced by the one before. A recoil doesn't come back that fast, so it stays. Taken
    # round the loop's end too. --keep-pops leaves them.
    if not a.keep_pops and len(images) >= 6:
        small = [np.asarray(im.reduce(4)).astype(np.float32) for im in images]
        n_im = len(images)
        dist = lambda i, j: float(np.abs(small[i % n_im] - small[j % n_im]).mean())
        popped = []
        for k in range(n_im):
            for m in (1, 2, 3):
                away = [dist(k - 1, k + j) for j in range(m)]
                if min(away) > 0.5 and dist(k - 1, k + m) < 0.3 * min(away):
                    for j in range(m):
                        images[(k + j) % n_im] = images[(k - 1) % n_im]
                        small[(k + j) % n_im] = small[(k - 1) % n_im]
                        images[(k + j) % n_im].save(os.path.join(out, "loop", "f%04d.png" % ((k + j) % n_im)))
                        popped.append((k + j) % n_im)
                    break
        if popped:
            print("  pops replaced by the frame before:", sorted(popped), flush=True)
    ms = round(1000 / fps)
    base = os.path.join(out, name + "_" + a.body)
    images[0].save(base + ".webp", save_all=True, append_images=images[1:], duration=ms, loop=0, lossless=True, method=4)
    images[0].save(base + ".apng", save_all=True, append_images=images[1:], duration=ms, loop=0, disposal=1, format="PNG")
    half = [im.resize((max(1, im.width // 2), max(1, im.height // 2)), Image.LANCZOS) for im in images]
    half[0].save(base + "_half.webp", save_all=True, append_images=half[1:], duration=ms, loop=0, quality=90, method=4)
    # The still: the frame whose outline spreads widest (bounding box area of what is opaque).
    def spread(im):
        al = np.asarray(im.getchannel("A")) > 128
        ys, xs = np.nonzero(al)
        return 0 if len(ys) == 0 else (xs.max() - xs.min()) * (ys.max() - ys.min())
    best = max(range(len(images)), key=lambda k: spread(images[k]))
    still = images[best]
    still.crop(still.getbbox()).save(base + "_still.png")
    m = len(images)
    sheet([images[-1], images[0], images[1 % m], images[m // 3], images[2 * m // 3]], base + "_check.png")
    json.dump({"take": os.path.abspath(folder), "name": name, "body": a.body, "first": int(first) + a.start, "frames": int(n),
               "kept": len(images), "fps": fps, "seconds": round(n / fps, 2), "seam": round(seam, 2), "size": list(images[0].size),
               "box": [int(x0), int(y0), int(x1), int(y1)], "still_frame": int(best)},
              open(os.path.join(out, "info.json"), "w"), indent=1)
    print("wrote", base, len(images), "frames", images[0].size, flush=True)


if __name__ == "__main__":
    main()
