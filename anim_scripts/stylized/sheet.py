"""Pastes look.py's renders side by side: sheet.py <prefix> <out> name..."""
import sys
from PIL import Image
pre, out, names = sys.argv[1], sys.argv[2], sys.argv[3:]
ims = [Image.open('%s_%s.png' % (pre, n)) for n in names]
h = max(i.height for i in ims); c = Image.new('RGB', (sum(i.width for i in ims), h), (40, 40, 40)); x = 0
for i in ims: c.paste(i, (x, 0)); x += i.width
c.save(out)
