"""The Workshop picture (About/Preview.png) from an autotest still: cropped, scaled to 1280x720 and titled.

    python3 anim_scripts/preview_title.py <still.png> <out.png> [--crop x,y,w,h] [--at x,y]

The still is one of `./autotest.sh preview --stills`'s pictures (dev_notes/autotest.md). --crop takes a box of it in its
own pixels (default: the whole picture), which is stretched to 16:9 if it isn't; --at puts the title's top left corner,
in pixels of the 1280x720 result (default 24,14). The title is the old picture's: "M3AT" large and white, and "Maru's 3D
Animated Toons" in cream beside it, both with a dark outline so they read over sky or ground, and a soft shade behind
the top of the picture.
"""
import argparse

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "/usr/share/fonts/truetype/ubuntu/Ubuntu[wdth,wght].ttf"
SIZE = (1280, 720)


def font(px, weight):
    f = ImageFont.truetype(FONT, px)
    try:
        f.set_variation_by_axes([100, weight])
    except Exception:
        pass
    return f


def outlined(draw, at, text, f, fill, edge, width):
    draw.text(at, text, font=f, fill=fill, stroke_width=width, stroke_fill=edge)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("still")
    ap.add_argument("out")
    ap.add_argument("--crop")
    ap.add_argument("--at", default="24,14")
    ap.add_argument("--size", type=int, default=150, help="the M3AT letters' height in pixels of the result")
    ap.add_argument("--sky", help="x0,x1,y1: in the still's pixels, rows 0..y1 from x0 to x1 painted with each row's sky "
                    "colour at x0 (takes IsoRim's sun halo out of the sky)")
    a = ap.parse_args()

    img = Image.open(a.still).convert("RGB")
    if a.sky:
        x0, x1, y1 = (int(v) for v in a.sky.split(","))
        px = img.load()
        for yy in range(y1):
            ref = [px[x0 - 8 - k, yy] for k in range(8)]
            c = tuple(sum(ch) // len(ref) for ch in zip(*ref))
            for xx in range(x0, min(x1, img.width)):
                px[xx, yy] = c
    if a.crop:
        x, y, w, h = (int(v) for v in a.crop.split(","))
        img = img.crop((x, y, x + w, y + h))
    img = img.resize(SIZE, Image.LANCZOS)

    # A soft dark shade down from the top, so the white title holds over a bright sky.
    shade = Image.new("L", SIZE, 0)
    sd = ImageDraw.Draw(shade)
    for row in range(200):
        sd.line([(0, row), (SIZE[0], row)], fill=int(110 * (1 - row / 200) ** 1.6))
    img = Image.composite(Image.new("RGB", SIZE, (20, 16, 36)), img, shade)

    tx, ty = (int(v) for v in a.at.split(","))
    k = a.size / 150
    big, small = font(a.size, 800), font(round(46 * k), 600)
    # A blurred drop shadow under both, then the outlined letters.
    shadow = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    sh = ImageDraw.Draw(shadow)
    wide = sh.textbbox((tx, ty), "M3AT", font=big)[2]
    sx = wide + round(22 * k)
    s1, s2 = ty + round(30 * k), ty + round(84 * k)
    sh.text((tx + 4, ty + 6), "M3AT", font=big, fill=(0, 0, 0, 170), stroke_width=10, stroke_fill=(0, 0, 0, 170))
    sh.text((sx + 3, s1 + 4), "Maru's 3D", font=small, fill=(0, 0, 0, 170), stroke_width=6, stroke_fill=(0, 0, 0, 170))
    sh.text((sx + 3, s2 + 4), "Animated Toons", font=small, fill=(0, 0, 0, 170), stroke_width=6, stroke_fill=(0, 0, 0, 170))
    shadow = shadow.filter(ImageFilter.GaussianBlur(6))
    img = Image.alpha_composite(img.convert("RGBA"), shadow)
    d = ImageDraw.Draw(img)
    outlined(d, (tx, ty), "M3AT", big, (255, 255, 255), (24, 18, 30), 8)
    outlined(d, (sx, s1), "Maru's 3D", small, (255, 236, 196), (24, 18, 30), 5)
    outlined(d, (sx, s2), "Animated Toons", small, (255, 236, 196), (24, 18, 30), 5)
    img.convert("RGB").save(a.out, optimize=True)


if __name__ == "__main__":
    main()
