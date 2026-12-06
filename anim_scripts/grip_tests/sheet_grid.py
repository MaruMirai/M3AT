# grid.py <run dir> <out prefix> [views...]: per weapon a column of its hold_close and drawn_close stills (view a, or b),
# cropped round the figure, labelled, 6 weapons a sheet.
import sys, os, re, glob
from PIL import Image, ImageDraw
d, out = sys.argv[1], sys.argv[2]
view = sys.argv[3] if len(sys.argv) > 3 else 'a'
files = sorted(os.listdir(d))
names = []
for f in files:
    m = re.match(r'.*?_\d+_(.+)_hold_close_' + view + r'\.png$', f)
    if m and m.group(1) not in names:
        names.append(m.group(1))
def find(n, k):
    for f in files:
        if re.match(r'.*?_\d+_' + re.escape(n) + '_' + k + '_' + view + r'\.png$', f):
            return os.path.join(d, f)
W, H = 330, 420
per = 6
for s in range(0, len(names), per):
    sheet = Image.new('RGB', (W * per, H * 2 + 20), 'black')
    dr = ImageDraw.Draw(sheet)
    for i, n in enumerate(names[s:s + per]):
        for j, k in enumerate(['hold_close', 'drawn_close']):
            p = find(n, k)
            if not p:
                continue
            im = Image.open(p)
            w, h = im.size
            im = im.crop((int(w * 0.32), int(h * 0.12), int(w * 0.68), int(h * 0.88))).resize((W, H))
            sheet.paste(im, (i * W, 20 + j * H))
        dr.text((i * W + 4, 4), n, fill='yellow')
    sheet.save('%s_%02d.png' % (out, s // per))
    print('%s_%02d.png' % (out, s // per), names[s:s + per])
