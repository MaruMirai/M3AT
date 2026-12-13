# The Parka's collar eased onto the body's weights: each vertex of its largest piece (the barrel) above COLLAR_FROM
# (make_parka's collar_z, 19.5 Blender units, in game cells) takes STRENGTH x s of the body's weights at its nearest
# point, s easing from 0 there to 1 at the collar's top edge, the rest its own. On its own weights (the chest's,
# spine.003-.005) the collar stayed with the chest as the head tipped or turned, and cut into the jaw's underside.
#   blender -b --python anim_scripts/parka_cuff/collar_weights.py -- <garment in> <out> [strength]
import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import hide_edges as H
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc
a = sys.argv[sys.argv.index('--') + 1:]
src, dst = a[0], a[1]
STRENGTH = float(a[2]) if len(a) > 2 else 1.0
COLLAR_FROM = 19.5 * 0.0424
C = os.path.dirname(os.path.abspath(src))
body = H.read_piece(os.path.join(C, 'skin.txt'))
bv, bt = body[0], [tuple(int(x) for x in t) for t in body[1]]
bwl = [[] for _ in bv]
for i, b, w in zip(*body[2]): bwl[int(i)].append((int(b), float(w)))
tree = BVHTree.FromPolygons(bv.tolist(), bt)
lines = open(src).readlines()
gv = np.array([[float(x) for x in l.split()[1:4]] for l in lines if l.startswith('v ')])
gf = [[int(x) for x in l.split()[1:4]] for l in lines if l.startswith('f ')]
place = {}; pid = [place.setdefault(tuple(np.round(p, 5)), len(place)) for p in gv]
par = list(range(len(place)))
def find(x):
    while par[x] != x: par[x] = par[par[x]]; x = par[x]
    return x
for t in gf:
    par[find(pid[t[0]])] = find(pid[t[1]]); par[find(pid[t[1]])] = find(pid[t[2]])
comp = np.array([find(pid[i]) for i in range(len(gv))])
barrel = max(set(comp), key=lambda k: (comp == k).sum())
top = gv[comp == barrel][:, 1].max()
out, vi, n = [], 0, 0
for l in lines:
    if l.startswith('w '):
        if comp[vi] == barrel and gv[vi][1] > COLLAR_FROM:
            s = (gv[vi][1] - COLLAR_FROM) / (top - COLLAR_FROM); s = s * s * (3 - 2 * s) * STRENGTH
            loc, _, ti, _ = tree.find_nearest(Vector(gv[vi]))
            tri = bt[ti]; bar = poly_3d_calc([Vector(bv[i]) for i in tri], loc)
            p = l.split()[1:]
            mix = {int(b): (1 - s) * float(w) for b, w in zip(p[::2], p[1::2])}
            for i, t in zip(tri, bar):
                for b, w in bwl[i]: mix[b] = mix.get(b, 0.0) + s * w * t
            mix = [(b, w) for b, w in mix.items() if w > 1e-4]; tot = sum(w for _, w in mix)
            l = 'w ' + ' '.join('%d %.5f' % (b, w / tot) for b, w in sorted(mix, key=lambda x: -x[1])) + '\n'
            n += 1
        vi += 1
    out.append(l)
open(dst, 'w').writelines(out)
print('COLLAR %d vertices eased onto the body\'s weights (strength %.2f, from y %.3f to %.3f)' % (n, STRENGTH, COLLAR_FROM, top))
