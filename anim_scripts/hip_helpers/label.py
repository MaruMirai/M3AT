"""Draw the vertex numbers render_hips.py saved (HIP_NUMBERS=1) on its pictures: python3 label.py <png> [more pngs]"""
import json, sys
from PIL import Image, ImageDraw, ImageFont
F = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 13)
for p in sys.argv[1:]:
    im = Image.open(p).convert('RGBA'); bg = Image.new('RGBA', im.size, (70, 70, 74, 255)); bg.alpha_composite(im); d = ImageDraw.Draw(bg)
    for i, (x, y) in json.load(open(p[:-4] + '.json')).items():
        X, Y = x * im.size[0], (1 - y) * im.size[1]; d.ellipse((X - 2, Y - 2, X + 2, Y + 2), fill=(255, 40, 40))
        d.text((X + 3, Y - 7), i, font=F, fill=(255, 255, 120), stroke_width=2, stroke_fill=(0, 0, 0))
    bg.convert('RGB').save(p[:-4] + '_num.png')
