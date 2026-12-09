"""Stacks head_look.py's close-ups and lineup.py's front view, one labelled row a variant.
  python3 head_sheet.py <scratch dir> <out.png> name=label ..."""
import sys
from PIL import Image, ImageDraw, ImageFont
S, out = sys.argv[1], sys.argv[2]
f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 24)
rows = []
for a in sys.argv[3:]:
    n, l = a.split('=', 1)
    hv = [Image.open(f'{S}/hv_{n}_{v}.png').resize((300, 350)) for v in ('front', 'three', 'side', 'back')]
    fr = Image.open(f'{S}/lv_{n}_front.png'); fr = fr.resize((int(fr.width * 350 / fr.height), 350))
    r = Image.new('RGB', (300 * 4 + fr.width, 390), (50, 50, 50))
    for i, h in enumerate(hv): r.paste(h, (i * 300, 40))
    r.paste(fr, (1200, 40)); ImageDraw.Draw(r).text((10, 8), l, fill=(235, 235, 235), font=f); rows.append(r)
o = Image.new('RGB', (max(r.width for r in rows), sum(r.height for r in rows)), (50, 50, 50)); y = 0
for r in rows: o.paste(r, (0, y)); y += r.height
o.save(out)
