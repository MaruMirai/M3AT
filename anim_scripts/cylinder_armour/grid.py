import sys, glob
from PIL import Image, ImageDraw
out, pre, poses, views = sys.argv[1], sys.argv[2], sys.argv[3].split(','), sys.argv[4].split(',')
ims = [[Image.open(f'{pre}_{p}_{v}.png') for v in views] for p in poses]
w, h = ims[0][0].size
s = Image.new('RGB', (w * len(views), h * len(poses)), 'white')
d = ImageDraw.Draw(s)
for i, row in enumerate(ims):
    for j, im in enumerate(row):
        s.paste(im, (j * w, i * h))
    d.text((6, i * h + 6), poses[i], fill=(255, 255, 255))
s.save(out)
