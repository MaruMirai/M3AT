"""rows.py SHOT.png: the parameter panel's slider rows on screen: for each label, its text and the
y (window, full size) of its number box; group headers marked. Uses tesseract's word boxes."""
import sys, subprocess, csv, io
from PIL import Image
im = Image.open(sys.argv[1]).crop((2195, 60, 2495, 1760))
im = im.resize((im.width * 2, im.height * 2)); im.save("_rows.png")
tsv = subprocess.run(["tesseract", "_rows.png", "-", "--psm", "4", "tsv"], capture_output=True, text=True).stdout
lines = {}
for r in csv.DictReader(io.StringIO(tsv), delimiter="\t"):
    if r["text"].strip() == "" or float(r["conf"]) < 30: continue
    key = (r["block_num"], r["par_num"], r["line_num"])
    x, y, h = int(r["left"]) / 2, int(r["top"]) / 2 + 60, int(r["height"]) / 2
    lines.setdefault(key, []).append((x, y + h / 2, r["text"]))
out = []
for k, ws in lines.items():
    label = " ".join(t for x, y, t in sorted(ws) if x < 200)
    val = " ".join(t for x, y, t in sorted(ws) if x >= 200)
    yc = sum(y for x, y, t in ws) / len(ws)
    if label: out.append((round(yc), label, val))
for y, l, v in sorted(out): print(f"{y}\t{l}\t{v}")
