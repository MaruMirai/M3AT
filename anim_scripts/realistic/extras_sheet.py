"""Garments on the realistic body at 6 heads (garments.py's fit), and head wear at 5, 6 and 7 (head_follow.py's).
  python extras_sheet.py <out prefix>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heads_sheet import *
out = os.path.abspath(sys.argv[1]); g = np.load(os.path.join(D, 'garments.npz')); w = np.load(os.path.join(D, 'headwear.npz'))
outfits = [('shirt, pants, boots', ['BasicShirt', 'Pants', 'Boots']), ('jacket, pants, gloves', ['Jacket', 'Pants', 'Boots', 'Gloves']), ('duster', ['Duster', 'Boots']), ('skirt', ['BasicShirt', 'Skirt'])]
VIEW['g'] = ('', 32, [(0, 1, 0), (-1, 0.5, 0)]); VIEW['w'] = ('', 13, [(-0.4, 1, 0), (-1, 0, 0)])
six = shrink_for(6); H6 = r['HV'] + six * SH
cols = [('chibi', 'rest', b.V, hd['V'], 1.0)] + [(k + ', 6 heads', k, X, H6, kept(six)) for k, X in
        {'Realistic': s.V, 'Fat': s.V + OWN['Fat'], 'Hulk': s.V + OWN['Hulk'], 'Female': s.V + b.keys['Female']}.items()]
for i, (lab, parts) in enumerate(outfits):
    vs = []
    for c, key, X, HV, k in cols:
        M, TT, n = [X, HV], [T], len(X) + len(HV)
        for p in parts: M.append(g[p + '__' + key]); TT.append(g[p + '__T'] + n); n += len(M[-1])
        vs.append((c, np.array([np.concatenate(M) * k]), np.concatenate(TT)))
    sheet(out + '_7_garments_%d.png' % (i + 1), [(lab, 'g', 0)], vs, lambda k, j: np.array([0, 0, 14.9]), None, 300)
names = [k[:-6] for k in w.files if k.endswith('__rest')]
# rows are the head wear, so each is drawn by itself; columns the head sizes
for lab, part in (('1', names[:3]), ('2', names[3:])):
    rows = []; V = []; cs = [('chibi', b.V, hd['V'], 0.0, 1.0), ('chibi, ShrinkHead 1', b.V, hd['V'] + SH, 1.0, 1.0)]
    cs += [('%d heads' % n, s.V, r['HV'] + shrink_for(n) * SH, shrink_for(n), kept(shrink_for(n))) for n in (5, 6, 7)]
    cs.append(('6 heads, exact moves',) + cs[3][1:])
    for nme in part:
        vs = []
        for c, X, HV, a, k in cs:
            base = w[nme + ('__Exact' if 'exact' in c else '__Realistic')] if 'heads' in c else w[nme + '__rest']
            M = np.concatenate([X, HV, base + a * w[nme + '__Shrink']]) * k; mid = HV.mean(0) * k
            vs.append((c, np.array([M - mid]), np.concatenate([T, w[nme + '__T'] + len(X) + len(HV)])))
        sheet('%s_8_headwear_%s.png' % (out, nme), [(nme, 'w', 0)], vs, lambda k, j: np.zeros(3), None, 250)
    from PIL import Image
    ims = [Image.open('%s_8_headwear_%s.png' % (out, n)) for n in part]
    im = Image.new('RGB', (ims[0].width, sum(x.height for x in ims)), 'white'); y = 0
    for x in ims: im.paste(x, (0, y)); y += x.height
    im.save('%s_8_headwear_%s.png' % (out, lab))
    for n in part: os.remove('%s_8_headwear_%s.png' % (out, n))
