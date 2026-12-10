"""Contact sheet of hats rendered by render.py beside their sprites over the head:
    python3 anim_scripts/hatbuild/contact.py <hat folder> <sprite folder> <out prefix>   (writes <out prefix>_1.png ...)"""
import sys, glob, os, numpy as np
from PIL import Image, ImageDraw
out, sprites, dest = sys.argv[1], sys.argv[2], sys.argv[3]
fs = sorted(glob.glob(out + '/render_*.png'))
rows = []
for f in fs:
    n = os.path.basename(f)[7:-4]
    r = Image.open(f).convert('RGB'); h = r.height
    strip = Image.new('RGB', (3 * h // 2, h), (40, 40, 40))
    for i, v in enumerate(['south', 'east', 'north']):
        hd = Image.fromarray(np.fromfile(os.path.expanduser('~/.cache/m3at-hatbuild/head_%s.rgba' % v), np.uint8).reshape(256, 256, 4), 'RGBA')
        hd.alpha_composite(Image.fromarray(np.fromfile('%s/%s_%s.rgba' % (sprites, n, v), np.uint8).reshape(256, 256, 4), 'RGBA'))
        hd = hd.crop((40, 30, 216, 206)).resize((h // 2, h // 2))
        strip.paste(hd, (i * h // 2, h // 4), hd)
    row = Image.new('RGB', (strip.width + r.width, h), (40, 40, 40))
    row.paste(strip, (0, 0)); row.paste(r, (strip.width, 0))
    ImageDraw.Draw(row).text((6, 6), n, fill=(255, 255, 120))
    rows.append(row.resize((row.width // 2, h // 2)))
per = 12
for k in range(0, len(rows), per):
    part = rows[k:k + per]
    sheet = Image.new('RGB', (part[0].width, sum(p.height for p in part)))
    y = 0
    for p in part:
        sheet.paste(p, (0, y)); y += p.height
    sheet.save('%s_%d.png' % (dest, k // per + 1))
    print('%s_%d.png' % (dest, k // per + 1))
