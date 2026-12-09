#!/usr/bin/env python3
"""Pawns cut out of the cutposes / cutanims autotest's photo pairs, as transparent PNGs and animations.

The autotest (Source/AutoTestCutouts.cs) photographs each moment offscreen once with everyone and once per subject with
that subject left out (IsoRim's CaptureViewOptions.FirstPersonPawn), on the same frozen frame, over an even carpet.
What differs is the pawn (and its shadow). Here:

- the hard mask: pixels that changed by more than THRESHOLD (largest channel, 0-255), but not those only dimmed evenly
  (the pawn's own shadow: each channel scaled alike, 0.45-0.97), holes filled back unless they are floor (unchanged:
  the floor seen through a gap between the legs is the same in both pictures), slivers and scraps taken off;
- soft edges: in a band round the mask's edge the pawn's colour F is taken from the nearest inside pixel and the floor's
  B from the picture without it, and the coverage is how far the picture went from B towards F,
  alpha = (C - B).(F - B) / |F - B|^2, the colour then unmixed, (C - (1 - alpha) B) / alpha. So no carpet colour is left
  in the fringe (the game's dark outline is what is blended there, and it is kept);
- --shadow: the pawn's shadow kept as see-through black (alpha = 1 - the dimming), so it can stand on any ground.

Usage:
  python3 anim_scripts/cutout_frames.py <folder> [--out <folder>] [--shadow] [--anim] [--fps 30] [--scale 0.5]
      [--only <tag prefix>] [--pad 12]
  <folder> holds <tag>_with.png and <tag>_wo0.png (_wo1.png ... for more subjects; every subject is kept).
  Stills (default): one <tag>.png a moment, cropped to the pawns.
  --anim: every frame cropped to one box (the union of all frames' boxes), written as frames/<tag>.png and as
      <name>.webp (animated, lossless alpha), <name>.apng, <name>.gif (one transparent colour, edges matted on
      --matte, default a dark grey), and <name>_check.png (a few frames on a loud background, for fringes).
"""
import argparse
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

THRESHOLD = 9          # a channel changed by more than this is the pawn (the floor is identical to the level)
UNCHANGED = 2          # at most this: the floor itself (a gap between the legs)
BAND = 2               # px each side of the hard edge where the coverage is worked out


def load(path):
    return np.asarray(Image.open(path).convert("RGB")).astype(np.float32)


def _grow1(m, px, axis):
    # A 1-D dilation by px each way: or of shifted copies, the shift doubling (log steps).
    out = m.copy()
    reach = 0
    step = 1
    while reach < px:
        k = min(step, px - reach)
        sh = np.zeros_like(out)
        sl = [slice(None)] * 2
        dl = [slice(None)] * 2
        sl[axis] = slice(k, None); dl[axis] = slice(None, -k)
        sh[tuple(dl)] |= out[tuple(sl)]
        sh[tuple(sl)] |= out[tuple(dl)]
        out |= sh
        reach += k
        step *= 2
    return out


def grow(mask, px):
    """A square dilation, px each way."""
    if px <= 0:
        return mask.copy()
    return _grow1(_grow1(mask.astype(bool), px, 0), px, 1)


def shrink(mask, px):
    """A square erosion, px each way (outside the picture counts as inside, as PIL's MinFilter)."""
    if px <= 0:
        return mask.copy()
    return ~grow(~mask.astype(bool), px)


def pieces_near(mask, keep_min=400):
    """The pieces of a mask kept: those over keep_min pixels (each pawn is one piece; scraps of floor go)."""
    lab = Image.fromarray(mask.astype(np.uint8) * 255).copy()
    out = np.zeros_like(mask)
    while True:
        ys, xs = np.nonzero(np.asarray(lab) == 255)
        if len(ys) == 0:
            break
        ImageDraw.floodfill(lab, (int(xs[0]), int(ys[0])), 64)
        one = np.asarray(lab) == 64
        if one.sum() >= keep_min:
            out |= one
        lab = Image.fromarray(np.where(one, 0, np.asarray(lab)).astype(np.uint8)).copy()
    return out


def largest_and_near(mask, reach=40):
    """The largest piece of a mask and any piece within reach px of it: one subject is one piece (its weapon and tail
    joined by the outline), and a stray scrap elsewhere (a cloud or bird that differed between the photos, 2026-12-08's
    chop take) goes."""
    lab = Image.fromarray(mask.astype(np.uint8) * 255).copy()
    pieces = []
    while True:
        ys, xs = np.nonzero(np.asarray(lab) == 255)
        if len(ys) == 0:
            break
        ImageDraw.floodfill(lab, (int(xs[0]), int(ys[0])), 64)
        one = np.asarray(lab) == 64
        pieces.append(one)
        lab = Image.fromarray(np.where(one, 0, np.asarray(lab)).astype(np.uint8)).copy()
    if not pieces:
        return mask
    big = max(pieces, key=lambda q: q.sum())
    near = grow(big, reach)
    out = big.copy()
    for q in pieces:
        if (q & near).any():
            out |= q
    return out


def fill_holes(body, floor, small=40):
    """Holes in the pawn filled back unless they are mostly floor and larger than small pixels."""
    h, w = body.shape
    pad = Image.new("L", (w + 2, h + 2), 0)
    pad.paste(Image.fromarray(body.astype(np.uint8) * 255), (1, 1))
    ImageDraw.floodfill(pad, (0, 0), 128)
    holes = np.asarray(pad)[1:-1, 1:-1] == 0
    keep = body.copy()
    lab = Image.fromarray(holes.astype(np.uint8) * 255).copy()
    while True:
        ys, xs = np.nonzero(np.asarray(lab) == 255)
        if len(ys) == 0:
            break
        ImageDraw.floodfill(lab, (int(xs[0]), int(ys[0])), 64)
        one = np.asarray(lab) == 64
        if one.sum() < small or floor[one].mean() < 0.5:
            keep |= one
        lab = Image.fromarray(np.where(one, 0, np.asarray(lab)).astype(np.uint8)).copy()
    return keep


def spread_colours(colour, known, steps):
    """Each unknown pixel given the mean colour of its known neighbours, a ring at a time (nearest inside colour)."""
    c = np.where(known[..., None], colour, 0.0)
    k = known.astype(np.float32)
    for _ in range(steps):
        cs = np.zeros_like(c)
        ks = np.zeros_like(k)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                cs += np.roll(np.roll(c, dy, 0), dx, 1)
                ks += np.roll(np.roll(k, dy, 0), dx, 1)
        new = (k == 0) & (ks > 0)
        c[new] = cs[new] / ks[new][:, None]
        k[new] = 1
    return c


def cut(with_png, without_pngs, shadow=False):
    """The cut-out (RGBA float array, the whole picture) of every subject left out in without_pngs."""
    full = load(with_png)
    H, W = full.shape[:2]
    backs = [load(wo) for wo in without_pngs]
    # Work in the box round what changed (with room for the shadow and the filters): flood fills are slow.
    changed_any = np.zeros((H, W), bool)
    for b in backs:
        changed_any |= np.abs(full - b).max(axis=2) > THRESHOLD
    ys, xs = np.nonzero(changed_any)
    out = np.zeros((H, W, 4), np.float32)
    if len(ys) == 0:
        return out
    m = 90
    win = (slice(max(0, ys.min() - m), min(H, ys.max() + 1 + m)), slice(max(0, xs.min() - m), min(W, xs.max() + 1 + m)))
    a = full[win]
    hard = np.zeros(a.shape[:2], bool)
    shade = np.zeros(a.shape[:2], np.float32)
    back = None
    for b in backs:
        b = b[win]
        diff = np.abs(a - b).max(axis=2)
        ratio = (a + 3) / (b + 3)
        spread = ratio.max(axis=2) - ratio.min(axis=2)
        dim = ratio.mean(axis=2)
        # The pawn's shadow on the floor: every channel dimmed alike. (The pawn's own dark parts over the floor change
        # its hue as well as dimming it, and the dark outline dims it far more.)
        # Only over the carpet (its hue, taken from the bottom rows of the picture without the pawn): a dark helmet
        # over the base's dark grey wall dimmed it evenly too.
        ref = np.median(backs[0][int(H * 0.94):].reshape(-1, 3), axis=0) + 3
        hue = (b + 3) / (b + 3).sum(axis=2, keepdims=True)
        floorlike = (np.abs(hue - ref / ref.sum()).max(axis=2) < 0.035) & (b.mean(axis=2) > ref.mean() * 0.45)
        shadowed = floorlike & (dim > 0.40) & (dim < 0.985) & (spread < 0.05 + 0.08 * (1 - dim))
        changed = (diff > THRESHOLD) & ~shadowed
        changed = shrink(grow(changed, 1), 1)          # (pinholes in the pawn closed)
        changed = grow(shrink(changed, 1), 1)          # (specks of noise off, so few pieces are left to look at)
        body = pieces_near(changed)
        # Edge notches (a bit of pawn that dimmed the floor evenly enough to pass for shadow) closed again, taking back
        # only pixels that did change.
        shut = shrink(grow(body, 6), 6)
        body = body | (shut & (diff > THRESHOLD))
        floor = (diff <= UNCHANGED) | shadowed
        body = fill_holes(body, floor)
        # Slivers under 5 px thick off (a stray line of floor), then scraps.
        opened = grow(shrink(body, 2), 2)
        body = largest_and_near(pieces_near(opened | (body & grow(opened, 2))))
        hard |= body
        if shadow:
            near = grow(body, 60) & ~body & shadowed
            shade = np.maximum(shade, np.where(near, np.clip(1 - dim, 0, 1), 0))
        back = b if back is None else np.where(body[..., None], b, back)
    # Soft edges: coverage in a band round the hard edge, the colour unmixed from the floor's.
    inner = shrink(hard, BAND)
    band = grow(hard, BAND) & ~inner
    F = spread_colours(a, inner, 2 * BAND + 3)
    B = back
    C = a
    d = F - B
    denom = (d * d).sum(axis=2)
    cov = np.clip(((C - B) * d).sum(axis=2) / np.maximum(denom, 1.0), 0, 1)
    weak = denom < 30 ** 2          # pawn and floor alike there: the hard mask decides
    alpha = np.where(inner, 1.0, np.where(band, np.where(weak, hard.astype(np.float32), cov), 0.0))
    alpha = np.where(alpha < 0.04, 0.0, alpha)
    col = np.where(alpha[..., None] > 0.25, (C - (1 - alpha[..., None]) * B) / np.maximum(alpha[..., None], 1e-3), F)
    col = np.clip(np.where(inner[..., None], C, col), 0, 255)
    alpha = alpha * 255
    if shadow:
        s = shade * 255
        black = (s > alpha) & (s > 0)
        col = np.where(black[..., None], 0, col)
        alpha = np.maximum(alpha, s)
    out[win + (slice(0, 3),)] = col
    out[win + (3,)] = alpha
    return out


def bbox(rgba, pad):
    ys, xs = np.nonzero(rgba[..., 3] > 0)
    h, w = rgba.shape[:2]
    return max(0, xs.min() - pad), max(0, ys.min() - pad), min(w, xs.max() + 1 + pad), min(h, ys.max() + 1 + pad)


def to_image(rgba):
    return Image.fromarray(np.clip(rgba + 0.5, 0, 255).astype(np.uint8), "RGBA")


def tags_in(folder, only):
    tags = sorted(os.path.basename(p)[:-len("_with.png")] for p in glob.glob(os.path.join(folder, "*_with.png")))
    return [t for t in tags if not only or t.startswith(only)]


def check_sheet(images, out, loud=(255, 0, 200)):
    """A few cut-outs side by side on a loud background and on white, each also 2x at its top, to look for fringes."""
    picks = images if len(images) <= 4 else [images[i * (len(images) - 1) // 3] for i in range(4)]
    w = sum(im.width for im in picks)
    h = max(im.height for im in picks)
    sheet = Image.new("RGB", (w, h * 2), loud)
    sheet.paste(Image.new("RGB", (w, h), (250, 250, 250)), (0, h))
    x = 0
    for im in picks:
        sheet.paste(im, (x, h - im.height), im)
        sheet.paste(im, (x, 2 * h - im.height), im)
        x += im.width
    sheet.save(out)


def contact_sheet(files, out, cell=260, cols=8, loud=(255, 0, 200)):
    """Cut-outs in a grid on a loud background, each named, to look over for fringes and holes."""
    rows = (len(files) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell, rows * (cell + 16)), loud)
    d = ImageDraw.Draw(sheet)
    for i, f in enumerate(files):
        im = Image.open(f).convert("RGBA")
        k = min(cell / im.width, cell / im.height)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        x, y = (i % cols) * cell, (i // cols) * (cell + 16)
        sheet.paste(im, (x + (cell - im.width) // 2, y + 16 + cell - im.height), im)
        d.text((x + 3, y + 2), os.path.splitext(os.path.basename(f))[0], fill=(255, 255, 255))
    sheet.save(out)


def main():
    if len(sys.argv) > 4 and sys.argv[1] == "--encode":
        # cutout_frames.py --encode <frames folder> <out folder> <name> [fps] [scale] [every]: the frames written again as
        # animations, scaled (e.g. 0.5) and keeping every n-th frame (fps divided to match), for smaller files.
        fdir, out, name = sys.argv[2:5]
        fps = float(sys.argv[5]) if len(sys.argv) > 5 else 30
        scale = float(sys.argv[6]) if len(sys.argv) > 6 else 1
        every = int(sys.argv[7]) if len(sys.argv) > 7 else 1
        os.makedirs(out, exist_ok=True)
        images = []
        for f in sorted(glob.glob(os.path.join(fdir, "*.png")))[::every]:
            im = Image.open(f).convert("RGBA")
            if scale != 1:
                im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
            images.append(im)
        write_anim(images, out, name, fps / every)
        return
    if len(sys.argv) > 2 and sys.argv[1] == "--sheet":
        # cutout_frames.py --sheet <out.png> <cut-out.png>...: a contact sheet on pink.
        contact_sheet(sys.argv[3:], sys.argv[2])
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--out")
    ap.add_argument("--shadow", action="store_true")
    ap.add_argument("--anim", action="store_true")
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--only")
    ap.add_argument("--pad", type=int, default=12)
    ap.add_argument("--name")
    ap.add_argument("--matte", default="40,40,46")
    args = ap.parse_args()
    folder = args.folder.rstrip("/")
    out = args.out or os.path.join(folder, "cut")
    os.makedirs(out, exist_ok=True)
    tags = tags_in(folder, args.only)
    if not tags:
        sys.exit("no *_with.png in " + folder)
    if not args.anim:
        for t in tags:
            wos = sorted(glob.glob(os.path.join(folder, t + "_wo*.png")))
            rgba = cut(os.path.join(folder, t + "_with.png"), wos, args.shadow)
            im = to_image(rgba).crop(bbox(rgba, args.pad))
            if args.scale != 1:
                im = im.resize((round(im.width * args.scale), round(im.height * args.scale)), Image.LANCZOS)
            im.save(os.path.join(out, t + ".png"))
            print(t, im.size)
        return
    # An animation: every frame cut, one box round all of them, frames written as they go (memory: a frame at a time).
    boxes = []
    frames_dir = os.path.join(out, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    tmp = []
    for t in tags:
        wos = sorted(glob.glob(os.path.join(folder, t + "_wo*.png")))
        rgba = cut(os.path.join(folder, t + "_with.png"), wos, args.shadow)
        box = bbox(rgba, args.pad)
        boxes.append(box)
        p = os.path.join(frames_dir, t + "_full.png")
        to_image(rgba).save(p)
        tmp.append(p)
        print(t, box, flush=True)
    x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes); y1 = max(b[3] for b in boxes)
    images = []
    for t, p in zip(tags, tmp):
        im = Image.open(p).crop((x0, y0, x1, y1))
        if args.scale != 1:
            im = im.resize((round(im.width * args.scale), round(im.height * args.scale)), Image.LANCZOS)
        im.load()
        os.remove(p)
        im.save(os.path.join(frames_dir, t + ".png"))
        images.append(im)
    write_anim(images, out, args.name or os.path.basename(folder), args.fps, args.matte)


def write_anim(images, out, name, fps, matte="40,40,46"):
    """The frames (RGBA images of one size) as <name>.webp, .apng, .gif and <name>_check.png in out."""
    ms = round(1000 / fps)
    images[0].save(os.path.join(out, name + ".webp"), save_all=True, append_images=images[1:], duration=ms, loop=0, lossless=True, method=4)
    images[0].save(os.path.join(out, name + ".apng"), save_all=True, append_images=images[1:], duration=ms, loop=0, disposal=1, format="PNG")
    # GIF: one fully see-through colour, so edges are matted on a colour first (the matte, near the game's outline).
    matte = tuple(int(v) for v in matte.split(","))
    gifs = []
    for im in images:
        a = np.asarray(im.getchannel("A"))
        flat = Image.new("RGB", im.size, matte)
        flat.paste(im, (0, 0), im)
        q = flat.quantize(colors=255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        qa = np.asarray(q).copy()
        qa[a < 110] = 255
        g = Image.fromarray(qa, "P")
        pal = q.getpalette()[:255 * 3] + [0, 0, 0]
        g.putpalette(pal)
        g.info["transparency"] = 255
        gifs.append(g)
    gifs[0].save(os.path.join(out, name + ".gif"), save_all=True, append_images=gifs[1:], duration=ms, loop=0, disposal=2, transparency=255, optimize=False)
    check_sheet(images, os.path.join(out, name + "_check.png"))
    print("wrote", name, len(images), "frames", images[0].size)


if __name__ == "__main__":
    main()
