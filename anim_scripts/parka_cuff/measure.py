# The signed gap between the drawn skin and the Parka at rest (positive: the skin under it), per body shape, for the shipped
# garment file or one given. Only skin points that project inside their nearest garment triangle (within 0.04) count, so a
# hand past the cuff's end, rightly outside, isn't taken for skin through it; the triangle's normal is turned to the
# skin's way. (A ray cast in from well inside the arm meets the sleeve's far wall first: don't measure that way.)
#   blender -b --python anim_scripts/parka_cuff/measure.py -- [garment file]
# Signed gap between drawn arm skin and the Parka (positive: under it), per body shape, for a garment file (argv after --,
# default the shipped one). Only skin points that project inside their nearest sleeve triangle count.
import sys, os, numpy as np
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts')
import hide_edges as H
from mathutils import Vector
from mathutils.geometry import intersect_point_tri
from mathutils.bvhtree import BVHTree
C = "/home/t/Programs/rimworld/M3AT/M3AT: Maru's 3D Animated Toons/Models/chibi"
a = sys.argv[sys.argv.index('--')+1:]
gpath = a[0] if a else os.path.join(C, 'garment_Parka.txt')
SHAPES = ['base','Male','Female','Hulk','Fat','Thin','Pregnant']
def keys(path):
    out, cur = {}, None
    for l in open(path):
        w = l.split()
        if not w: continue
        if w[0] == 'key': cur = out.setdefault(w[1], {})
        elif w[0] == 'd' and cur is not None: cur[int(w[1])] = np.array([float(x) for x in w[2:5]])
        elif w[0] != 'd': cur = None
    return out
body = H.read_piece(os.path.join(C, 'skin.txt')); g = H.read_piece(gpath)
bk, gk = keys(os.path.join(C, 'skin.txt')), keys(gpath)
opens = {int(x) for l in open(gpath) if l.startswith('opens ') for x in l.split()[1:]}
hidden = set(g[3]) - opens
tris = np.array(body[1]); gt = [tuple(int(x) for x in t) for t in g[1]]
rest, _ = H.read_anim(C, 1000)
names = [l.split()[1] for l in open(os.path.join(C,'anim.txt')) if l.startswith('bone ')]
bw = H.weight_matrix(len(body[0]), body[2], len(rest))
drawn = sorted({int(v) for i in range(len(tris)) if i not in hidden for v in tris[i]})
def gaps(push=None, cand=drawn, reach=0.04):
    res = {}
    for s in SHAPES:
        bv = body[0].copy(); gv = g[0].copy() if push is None else g[0] + push
        if s != 'base':
            for i,d in bk.get(s,{}).items(): bv[i] += d
            for i,d in gk.get(s,{}).items(): gv[i] += d
        bn = H.vertex_normals(bv[None], tris)[0]
        tree = BVHTree.FromPolygons(gv.tolist(), gt)
        for v in cand:
            p = Vector(bv[v]); q, nf, fi, d = tree.find_nearest(p, reach)
            if q is None: continue
            t = [Vector(gv[k]) for k in gt[fi]]
            if intersect_point_tri(p, *t) is None: continue
            nf = Vector(nf)
            if nf.dot(Vector(bn[v])) < 0: nf = -nf
            res.setdefault(v, {})[s] = -(p - q).dot(nf)
    return res
if __name__ == '__main__':
    r = gaps()
    rows = sorted((min(x.values()), v) for v, x in r.items())
    print('drawn skin within 0.04 of the parka:', len(r))
    for m, v in rows[:30]:
        print('v%-4d %-14s min %+.4f  ' % (v, names[int(np.argmax(bw[v]))], m) + ' '.join('%s %+.3f' % (s[:2], r[v][s]) for s in SHAPES if s in r[v]))
