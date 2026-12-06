# ba.py <before dir> <after dir> <out> <still kind e.g. drawn_close> <view a|b> <weapons...>: per weapon before over after.
import sys, os, re
from PIL import Image, ImageDraw
b, a, out, kind, view = sys.argv[1:6]
ws = sys.argv[6:]
def find(d, n):
    for f in sorted(os.listdir(d)):
        if re.match(r'.*?_\d+_' + re.escape(n) + '_' + kind + '_' + view + r'\.png$', f):
            return os.path.join(d, f)
W, H = 300, 380
sheet = Image.new('RGB', (W * len(ws), H * 2 + 16), 'black')
dr = ImageDraw.Draw(sheet)
for i, n in enumerate(ws):
    for j, d in enumerate([b, a]):
        p = find(d, n)
        if not p: continue
        im = Image.open(p); w, h = im.size
        sheet.paste(im.crop((int(w*.34), int(h*.15), int(w*.66), int(h*.85))).resize((W, H)), (i * W, 16 + j * H))
    dr.text((i * W + 3, 2), n, fill='yellow')
sheet.save(out)
