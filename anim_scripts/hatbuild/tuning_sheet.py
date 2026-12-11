"""Contact sheets of a builthats run with M3AT_HAT_BOTH: python3 tuning_sheet.py <run folder> <out prefix>. A row an item: its
three sprites (sprites/), then the stand-in and the built hat from the front, 90 degrees round and the play camera,
with overhead.tsv's stand-in and the report's build note. Run in the folder holding overhead.tsv and sprites/; the run
folder needs report.md (several runs: link their pictures into one folder and join their reports)."""
# sheet.py <run folder> <out prefix> : rows per item: sprites | stand-in 0,35,play | built 0,35,play
import sys, os, glob, re
from PIL import Image, ImageDraw, ImageFont
run, dest = sys.argv[1], sys.argv[2]
info = {}
for line in open('overhead.tsv'):
    p = line.rstrip('\n').split('\t'); info[p[2]] = p
notes = {}
rep = open(os.path.join(run, 'report.md')).read()
for m in re.finditer(r'^- (\S+) \(([^)]*)\): (.*)$', rep, re.M): notes[m.group(1)] = m.group(3)
files = sorted(glob.glob(run + '/builthats_*.png'))
by = {}
for f in files:
    m = re.match(r'builthats_\d+_(.+)_(si|bh)_(0|35|play)_(a|b)\.png', os.path.basename(f))
    if m: by.setdefault(m.group(1), {})[(m.group(2), m.group(3), m.group(4))] = f
H = 180
try: font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 13)
except Exception: font = None
rows = []
for name in sorted(by, key=lambda n: (info.get(n, ['', '', n])[0], n)):
    d = by[name]
    tiles = []
    for v in ('south', 'east', 'north'):
        p = 'sprites/%s_%s.png' % (name, v)
        t = Image.new('RGB', (H, H), (90, 90, 90))
        if os.path.exists(p):
            s = Image.open(p).convert('RGBA'); s.thumbnail((H, H)); t.paste(s, ((H - s.width) // 2, (H - s.height) // 2), s)
        tiles.append(t)
    for k in ('si', 'bh'):
        for view, side in (('0', 'a'), ('0', 'b'), ('play', 'a')):
            f = d.get((k, view, side))
            t = Image.new('RGB', (H, H), (0, 0, 0))
            if f:
                im = Image.open(f).convert('RGB')
                w, h = im.size
                if view != 'play':   # close shots: the head is in the upper middle
                    c = min(w, h) * 0.62
                    im = im.crop((int(w / 2 - c / 2), int(h * 0.02), int(w / 2 + c / 2), int(h * 0.02 + c)))
                else:
                    c = min(w, h) * 0.75
                    im = im.crop((int(w / 2 - c / 2), int(h / 2 - c / 2), int(w / 2 + c / 2), int(h / 2 + c / 2)))
                t = im.resize((H, H))
            tiles.append(t)
    row = Image.new('RGB', (H * len(tiles) + 16, H + 22), (30, 30, 30))
    for i, t in enumerate(tiles):
        x = i * H + (8 if i >= 3 else 0) + (8 if i >= 6 else 0)
        row.paste(t, (x, 22))
    p = info.get(name, ['', '', name, '', '', '', '-', '?'])
    dr = ImageDraw.Draw(row)
    dr.text((4, 3), '%s  "%s"   stand-in: %s%s   built: %s' % (name, p[3], p[7], ' (TUNED)' if p[6] != '-' else '', notes.get(name, '?')), fill=(255, 255, 120), font=font)
    rows.append(row)
per = 8
for k in range(0, len(rows), per):
    part = rows[k:k + per]
    sh = Image.new('RGB', (max(r.width for r in part), sum(r.height for r in part)), (30, 30, 30))
    y = 0
    for r in part: sh.paste(r, (0, y)); y += r.height
    sh.save('%s_%02d.png' % (dest, k // per + 1))
print(len(rows), 'rows')
