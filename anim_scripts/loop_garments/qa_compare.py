"""Puts qa.py's results side by side: python3 qa_compare.py <label>=<qa.json> ... [--worst n]. Per garment and set: the
skin (or inner layer) coming through and the holes, the mean and the most over the poses in the body's own shape, then
over every body shape (rig units squared, as seen), and the worst pose."""
import json, sys
a = sys.argv[1:]
sets = [(x.split('=')[0], json.load(open(x.split('=')[1]))) for x in a if '=' in x]
KEYS = ('Fat', 'Hulk', 'Thin', 'Female', 'Male')
names = sorted({n for _, r in sets for n in r})
print('%-24s %-10s %-11s %5s | %-35s | %-35s | %s' % ('garment', 'set', 'layer', 'tris', 'through: mean most pose', 'holes: mean most pose', 'shapes: through, holes (most)'))
for n in names:
    for lab, r in sets:
        if n not in r or 'through' not in r[n]:
            continue
        t, h = r[n]['through'], r[n]['holes']
        own = [p for p in t if p.split(' ')[0] not in KEYS]
        shp = [p for p in t if p.split(' ')[0] in KEYS]
        layers = sorted({l for p in t for l in t[p]})
        for l in layers:
            v = [(t[p].get(l, [0])[0], p) for p in own]
            hv = [(h[p][0], p) for p in own]
            s = max([(t[p].get(l, [0])[0], p) for p in shp] or [(0, '-')])
            hs = max([(h[p][0], p) for p in shp] or [(0, '-')])
            f = lambda x: '%.2f %.2f %-24s' % (sum(q for q, _ in x) / len(x), max(x)[0], max(x)[1][:24])
            print('%-24s %-10s %-11s %5s | %s | %s | %.2f %s, %.2f %s' % (n[:24], lab, l, r[n].get('triangles', ''), f(v), f(hv), s[0], s[1][:22], hs[0], hs[1][:22]))
