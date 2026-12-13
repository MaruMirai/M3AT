#!/usr/bin/env python3
"""Draft layouts for M3AT's Workshop thumbnail (About/Preview.png, 1280x720) from cut-out pawns (cutout_frames.py).

    python3 anim_scripts/thumb_layouts.py <spec.json> <out.png>

The spec names the pawns and where they stand:
    {"background": "purple" | "dusk" | "teal" | "night", "title": "left" | "centre" | "none", "floor": 0.97,
     "pawns": [{"file": "cut/m3_y-25.png", "x": 0.18, "h": 0.78, "flip": false, "z": 0, "bright": 1.1}, ...]}
x is the pawn's middle across the picture (0-1), h its height as a share of the picture's, floor where the feet stand
(a share of the height, from the top), z the drawing order (higher in front). A pawn's own size is kept relative to the
others when "h" is left out and "scale" given instead (a share of the picture's height per 1000 px of the cut-out), so
a child stays smaller than a hulk: the cut-outs were all taken from the same distance.
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from preview_title import font  # noqa: E402

W, H = 1280, 720

BACKGROUNDS = {
    # top colour, bottom colour, glow colour behind the pawns
    "purple": ((44, 30, 66), (22, 16, 34), (92, 70, 130)),
    "dusk": ((58, 44, 84), (130, 74, 82), (240, 170, 120)),
    "teal": ((18, 52, 64), (10, 24, 32), (60, 140, 150)),
    "night": ((20, 22, 34), (8, 8, 14), (70, 80, 120)),
}


def background(name):
    top, bottom, glow = BACKGROUNDS[name]
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    # A soft glow low in the middle, the pawns standing in it.
    g = Image.new("L", (W, H), 0)
    ImageDraw.Draw(g).ellipse([W * 0.12, H * 0.35, W * 0.88, H * 1.25], fill=120)
    g = g.filter(ImageFilter.GaussianBlur(110))
    img = Image.composite(Image.new("RGB", (W, H), glow), img, g)
    return img


def title(img, where, subtitle=True, size=150, at=None, offset=None):
    """The title over the picture: "left" (M3AT with the subtitle in two lines beside it), "centre", or "none".
    subtitle False: M3AT alone. size: the letters' height in pixels; at: (x, y) of its top left, else the default place."""
    if where == "none":
        return img
    k = size / 150
    big, small = font(size, 800), font(round(46 * k), 600)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = ImageDraw.Draw(shadow)
    wide = sh.textbbox((0, 0), "M3AT", font=big)[2]
    if where == "centre":
        sub = sh.textbbox((0, 0), "Maru's 3D Animated Toons", font=small)[2]
        tx, ty = (W - wide) // 2, 6
        lines = [((W - sub) // 2, ty + round(160 * k), "Maru's 3D Animated Toons")]
    else:
        tx, ty = 24, 14
        sx = tx + wide + round(22 * k)
        lines = [(sx, ty + round(30 * k), "Maru's 3D"), (sx, ty + round(84 * k), "Animated Toons")]
    if at in ("br", "bl", "tr", "tl", "bm", "tm"):   # (a corner or the middle of an edge: the letters' own box 28 px in, 22 px down/up)
        box = sh.textbbox((0, 0), "M3AT", font=big)
        at = ((W - box[2] - box[0]) // 2 if at[1] == "m" else W - box[2] - 28 if at[1] == "r" else 28 - box[0],
              H - box[3] - 22 if at[0] == "b" else 22 - box[1])
        lines = []
    if offset:   # ("title_offset" [dx, dy] px: moved from where it would be, e.g. a corner's place nudged down)
        at = (at[0] + offset[0], at[1] + offset[1]) if at is not None else (tx + offset[0], ty + offset[1])
    if at is not None:
        dx, dy = at[0] - tx, at[1] - ty
        tx, ty = at
        lines = [(x + dx, y + dy, t) for x, y, t in lines]
    if not subtitle:
        lines = []
    sh.text((tx + 4, ty + 6), "M3AT", font=big, fill=(0, 0, 0, 170), stroke_width=round(10 * k), stroke_fill=(0, 0, 0, 170))
    for x, y, t in lines:
        sh.text((x + 3, y + 4), t, font=small, fill=(0, 0, 0, 170), stroke_width=6, stroke_fill=(0, 0, 0, 170))
    img = Image.alpha_composite(img.convert("RGBA"), shadow.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(img)
    d.text((tx, ty), "M3AT", font=big, fill=(255, 255, 255), stroke_width=round(8 * k), stroke_fill=(24, 18, 30))
    for x, y, t in lines:
        d.text((x, y), t, font=small, fill=(255, 236, 196), stroke_width=5, stroke_fill=(24, 18, 30))
    return img


def title_of(img, spec):
    """The title as a spec asks: "title", "subtitle" (default true), "title_size", "title_at" [x, y] or a corner
    ("tl", "tr", "bl", "br") or an edge's middle ("tm", "bm"); "title_alpha" below 1 for a see-through title; "title_behind" true draws it under the pawns;
    "title_offset" [dx, dy] px nudges it from that place."""
    alpha = spec.get("title_alpha", 1.0)   # (below 1: the title see-through, letters and their shadow alike)
    if alpha >= 1:
        return title(img, spec.get("title", "left"), spec.get("subtitle", True), spec.get("title_size", 150), spec.get("title_at"), spec.get("title_offset"))
    layer = title(Image.new("RGBA", img.size, (0, 0, 0, 0)), spec.get("title", "left"), spec.get("subtitle", True),
                  spec.get("title_size", 150), spec.get("title_at"), spec.get("title_offset"))
    layer.putalpha(layer.getchannel("A").point(lambda v: round(v * alpha)))
    return Image.alpha_composite(img.convert("RGBA"), layer)


def main():
    spec_path, out = sys.argv[1], sys.argv[2]
    spec = json.load(open(spec_path))
    base = os.path.dirname(os.path.abspath(spec_path))
    img = background(spec.get("background", "purple")).convert("RGBA")
    if spec.get("title_behind"):   # (the title drawn on the background, the pawns standing in front of it)
        img = title_of(img, spec)
    floor = spec.get("floor", 0.97) * H
    # (a pawn with "over_title" true is drawn over the title, the rest under it: one letter tucked behind one figure while
    # the title lies over the others, 2026-12-13)
    titled = bool(spec.get("title_behind"))
    for p in sorted(spec["pawns"], key=lambda p: (1 if p.get("over_title") else 0, p.get("z", 0))):
        if p.get("over_title") and not titled:
            img = title_of(img, spec)
            titled = True
        im = Image.open(os.path.join(base, p["file"])).convert("RGBA")
        im = im.crop(im.getchannel("A").getbbox())
        if p.get("flip"):
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        h = round(p["h"] * H) if "h" in p else round(im.height * p["scale"] * H / 1000)
        im = im.resize((round(im.width * h / im.height), h), Image.LANCZOS)
        a = im.getchannel("A")
        im = ImageEnhance.Brightness(im.convert("RGB")).enhance(p.get("bright", 1.1)).convert("RGBA")
        im.putalpha(a)
        x = round(p["x"] * W - im.width / 2 + p.get("dx", 0) * im.width)
        y = round(floor - h + p.get("lift", 0) * H)
        # A soft shadow under the feet.
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        fx0, fx1 = x + im.width * p.get("feet0", 0.2), x + im.width * p.get("feet1", 0.8)
        ImageDraw.Draw(sh).ellipse([fx0, y + h - H * 0.03, fx1, y + h + H * 0.012], fill=(0, 0, 0, p.get("shade", 70)))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(9)))
        img.alpha_composite(im, (x, y)) if x >= 0 and y >= 0 else img.paste(im, (x, y), im)
    if not titled:
        img = title_of(img, spec)
    img.convert("RGB").save(out, optimize=True)
    print(out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
