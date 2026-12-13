"""Before/after pictures for a devlog: the same autotest still from two runs side by side, labelled.

python3 anim_scripts/devlog/release_pair.py <out.png> <before.png> <after.png> [more.png ...] [x0,y0,x1,y1] [--labels "0.5.0|Now|..."] [--width W]
The crop is in fractions of the picture (both pictures are cut the same). Several pairs can be stacked into one sheet:
python3 anim_scripts/devlog/release_pair.py --stack <out.png> <pair.png> ...
Made 2026-12-12 for the 0.5.0-against-now set (previews/devlog_0.5.0_2026-12-12).
"""
import sys
from PIL import Image, ImageDraw, ImageFont

def font(size):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()

def label(img, text):
    d = ImageDraw.Draw(img)
    f = font(max(16, min(img.height // 18, img.width // 15)))
    d.text((12, 8), text, font=f, fill="white", stroke_width=max(2, img.height // 200), stroke_fill="black")

def main(argv):
    if argv[0] == "--stack":
        out, parts = argv[1], [Image.open(p).convert("RGB") for p in argv[2:]]
        w = max(p.width for p in parts)
        sheet = Image.new("RGB", (w, sum(p.height for p in parts) + 6 * (len(parts) - 1)), "white")
        y = 0
        for p in parts:
            sheet.paste(p, (0, y)); y += p.height + 6
        sheet.save(out); return
    labels, width = ["0.5.0", "Now"], None
    if "--labels" in argv:
        i = argv.index("--labels"); labels = argv[i + 1].split("|"); del argv[i:i + 2]
    if "--width" in argv:
        i = argv.index("--width"); width = int(argv[i + 1]); del argv[i:i + 2]
    out, images = argv[0], [Image.open(p).convert("RGB") for p in argv[1:] if p.lower().endswith(".png")]
    crops = [p for p in argv[1:] if not p.lower().endswith(".png")]
    if crops:
        x0, y0, x1, y1 = map(float, crops[0].split(","))
        images = [im.crop((int(x0 * im.width), int(y0 * im.height), int(x1 * im.width), int(y1 * im.height))) for im in images]
    if width:
        images = [im.resize((width, int(im.height * width / im.width)), Image.LANCZOS) for im in images]
    for im, text in zip(images, labels):
        label(im, text)
    sheet = Image.new("RGB", (sum(im.width for im in images) + 6 * (len(images) - 1), max(im.height for im in images)), "white")
    x = 0
    for im in images:
        sheet.paste(im, (x, 0)); x += im.width + 6
    sheet.save(out)

if __name__ == "__main__":
    main(sys.argv[1:])
