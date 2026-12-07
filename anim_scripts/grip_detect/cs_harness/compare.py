"""Compares the C# spots (Main.cs's output) with model_detect.py's on the same gripsheet: every spot, the fore part's gap
and span, the 'how'. Prints the largest differences.   python3 compare.py <grip_review.json> <cs_spots.txt>"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import json  # noqa: E402
from model_detect import detect, read_scales  # noqa: E402

src, cs = sys.argv[1], sys.argv[2]
mine, extra = {}, {}
for line in open(cs):
    s = line.split()
    if line.startswith('#'):
        if s[2] == 'foregap':   # '# <def> foregap <gap> span <u0> <u1>'
            extra.setdefault(s[1], {}).update(foregap=[s[3]], span=s[5:7])
        else:
            extra.setdefault(s[1], {})[s[2]] = s[3:]
    else:
        mine[(s[0], s[2])] = np.array([float(s[3]), float(s[4])])
scales = read_scales()
py, pyx = {}, {}
for e in json.load(open(src)):
    if e['variant'] != 'model' or e.get('thrown') or e.get('type') == 'grenade':
        continue
    m, o, how, v = detect(e, e.get('scale') or scales.get(e['def'], 0.6))
    for name, p in (('main', m), ('off', o), ('fore', v.fore)):
        if p is not None:
            py[(e['def'], name)] = np.array(v.uv(p))
    x = {'how': how.split(', ')}
    if v.fore is not None:
        x['foregap'] = [v.fore_gap]
        x['span'] = [v.fore_span[0] / v.ds[0], v.fore_span[1] / v.ds[0]]
    pyx[e['def']] = x
worst = []
for k in sorted(set(py) | set(mine)):
    if k not in py or k not in mine:
        print('only in', 'python' if k in py else 'C#', k)
        continue
    worst.append((float(np.abs(py[k] - mine[k]).max()), k))
worst.sort(reverse=True)
print('%d spots compared; largest differences (u/v):' % len(worst))
for d, k in worst[:8]:
    print('  %.5f %s' % (d, k))
bad = 0
for d, x in pyx.items():
    c = extra.get(d, {})
    how_c = ' '.join(c.get('how', []))
    if how_c != ', '.join(x['how']):
        print('how differs', d, '|', how_c, '|', ', '.join(x['how']))
        bad += 1
    if 'foregap' in x:
        g = abs(float(c['foregap'][0]) - x['foregap'][0]) if 'foregap' in c else 1e9
        sp = max(abs(float(a) - b) for a, b in zip(c['span'], x['span'])) if 'span' in c else 1e9
        if g > 1e-3 or sp > 1e-3:
            print('fore gap/span differs', d, g, sp)
            bad += 1
print('how / fore mismatches:', bad)
