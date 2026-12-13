"""Our toon head beside the sources' textured faces (renders/views_*.png), front and
three-quarter, each cropped to the face: look_compare.py <tag> [models]."""
import sys
from PIL import Image, ImageDraw
D = "../../previews/anime_faces_2026-12-12/"
tag = sys.argv[1]; models = sys.argv[2:] or ["coco", "chocolat", "raddoll", "luu", "nyasuka"]
cells = []
ours_f = Image.open(D + f"heads/{tag}_0_0.png").convert("RGB"); ours_q = Image.open(D + f"heads/{tag}_35_15.png").convert("RGB")
def crop_ours(im):  # the face: the eye line is 0.25 under the render's middle; 3.3 units across 420 px
    s = 420 / 3.3; cx, cy = 210, 210 + 0.25 * s
    return im.crop((int(cx - 1.25 * s), int(cy - 1.0 * s), int(cx + 1.25 * s), int(cy + 1.5 * s))).resize((300, 300))
cells.append(("ours " + tag, crop_ours(ours_f), crop_ours(ours_q)))
for m in models:
    v = Image.open(D + f"renders/views_{m}.png").convert("RGB")
    w = 360
    f = v.crop((4, 22, 4 + w, 22 + w)); q = v.crop((4 + 2 * (w + 4), 22, 4 + 2 * (w + 4) + w, 22 + w))
    cells.append((m, f.resize((300, 300)), q.resize((300, 300))))
S = Image.new("RGB", (len(cells) * 304, 2 * 304 + 20), (30, 30, 30)); dr = ImageDraw.Draw(S)
for i, (n, a, b) in enumerate(cells):
    S.paste(a, (i * 304, 20)); S.paste(b, (i * 304, 324)); dr.text((i * 304 + 4, 4), n, fill=(230, 230, 230))
S.save(D + f"heads/look_{tag}.png")
