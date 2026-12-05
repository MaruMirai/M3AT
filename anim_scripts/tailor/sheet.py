"""Lays render.py's rows out as one labelled sheet.

    python3 anim_scripts/tailor/sheet.py <out.png> <prefix> <label for row 0> [<label for row 1> ...]
"""
import glob
import sys

from PIL import Image, ImageDraw, ImageFont

out, prefix, labels = sys.argv[1], sys.argv[2], sys.argv[3:]
rows = []
for i, lab in enumerate(labels):
    ims = [Image.open('%s_%d_%s.png' % (prefix, i, v)).convert('RGB') for v in ('front', 'three', 'side', 'back')]
    w, h = ims[0].size
    row = Image.new('RGB', (w * 4, h + 34), 'white')
    for k, im in enumerate(ims):
        row.paste(im, (k * w, 34))
    d = ImageDraw.Draw(row)
    try:
        font = ImageFont.truetype('DejaVuSans-Bold.ttf', 22)
    except OSError:
        font = ImageFont.load_default()
    d.text((10, 5), lab, fill='black', font=font)
    rows.append(row)
W = max(r.size[0] for r in rows)
H = sum(r.size[1] for r in rows)
sheet = Image.new('RGB', (W, H), 'white')
y = 0
for r in rows:
    sheet.paste(r, (0, y))
    y += r.size[1]
sheet.save(out)
print(out)
