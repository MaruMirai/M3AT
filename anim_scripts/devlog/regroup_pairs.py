"""Lays compare_bodies.py's / compare_basic_poses.py's before-and-after pairs out two to a row with both befores on the left and both
afters on the right (Before A, Before B | After A, After B), in place of their sheets' pair after pair. A tag drawn only on a
pair's before cell (M, F, or the pose's name) is drawn on its after cell too, as both are needed to tell which goes with which.
   python3 anim_scripts/devlog/regroup_pairs.py <out.png> <pair.png>[:tag] ...   (pairs in order, two to a row)"""
import sys
from PIL import Image, ImageDraw, ImageFont
W, GAP = 600, 6   # a cell's width and the gap inside a pair, as the compare scripts draw them
FB = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
out, items = sys.argv[1], [a.rsplit(':', 1) if ':' in a else (a, '') for a in sys.argv[2:]]
cells = []
for path, tag in items:
    im = Image.open(path).convert('RGB'); H = im.size[1]
    b, a = im.crop((0, 0, W, H)), im.crop((W + GAP, 0, 2 * W + GAP, H))
    if tag:
        n = 56 if len(tag) <= 2 else 30; ImageDraw.Draw(a).text((18, H - 24 - n), tag, font=ImageFont.truetype(FB, n), fill=(255, 236, 150), stroke_width=n // 9, stroke_fill=(30, 22, 18))
    cells.append((b, a))
H = cells[0][0].size[1]; rows = (len(cells) + 1) // 2; MID = 4 * GAP
sheet = Image.new('RGB', (4 * W + 2 * GAP + MID, rows * H + (rows - 1) * 2 * GAP), (24, 18, 15))
for r in range(rows):
    pair = cells[2 * r: 2 * r + 2]; y = r * (H + 2 * GAP)
    for i, (b, a) in enumerate(pair):
        sheet.paste(b, (i * (W + GAP), y)); sheet.paste(a, (2 * W + GAP + MID + i * (W + GAP), y))
sheet.save(out); print('saved', out, sheet.size)
