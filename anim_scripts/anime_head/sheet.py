"""Lay out gen_head.py's renders: one row per head (sheet.py <out.png> <tag> ...)."""
import sys
from PIL import Image, ImageDraw
D = "../../previews/anime_faces_2026-12-12/heads/"
out, tags = sys.argv[1], sys.argv[2:]
V = ("0_0", "0_35", "35_15", "90_0")
rows = []
for t in tags:
    ims = [Image.open(D + f"{t}_{v}.png").convert("RGB") for v in V]
    r = Image.new("RGB", (sum(i.width for i in ims), ims[0].height + 16), (30, 30, 30)); x = 0
    for i in ims: r.paste(i, (x, 16)); x += i.width
    ImageDraw.Draw(r).text((4, 2), t, fill=(230, 230, 230)); rows.append(r)
S = Image.new("RGB", (rows[0].width, sum(r.height for r in rows)))
y = 0
for r in rows: S.paste(r, (0, y)); y += r.height
S.save(D + out)
