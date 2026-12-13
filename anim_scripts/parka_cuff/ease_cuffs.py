# Eases the Parka's cuffs out where the drawn wrist and forearm skin (its opens triangles: hide_edges.py keeps them drawn as
# some clips swing the cuff off them) is through the sleeve or nearer than CLEAR under it, in every body shape at rest
# (measure.SHAPES), so it doesn't come through the sleeve's underside as a jagged notch. Each round, every short skin point
# asks the sleeve triangle over it (found as measure.py does) to move out along its normal by what it lacks, eased over
# BLEND; the biggest ask per vertex is taken, 0.7 of it applied; then made mirror-exact. Writes the moved garment file
# (OUT_TXT) and the per-vertex move in game cells (OUT_NPY); dev_notes/garment_scripts.md (Parka, cuffs eased) says how it
# was carried into Models/garments/Parka.glb (the move times (-1, 1, 1) / 0.0424, vertices in the same order).
#   OUT_TXT=... OUT_NPY=... blender -b --python anim_scripts/parka_cuff/ease_cuffs.py --
import sys, os, numpy as np
sys.argv = sys.argv[:sys.argv.index('--')+1]   # measure.py reads the shipped parka
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure as M
out_txt, out_npy = os.environ['OUT_TXT'], os.environ['OUT_NPY']
from mathutils import Vector
from mathutils.bvhtree import BVHTree
CLEAR, BLEND = 0.012, 0.04
arm = [i for i,n in enumerate(M.names) if n.startswith(('forearm','hand','wrist_half','fore_roll','fore_twist'))]
cand = [v for v in M.drawn if M.bw[v, arm].sum() > 0.5]
g0 = M.g[0]
push = np.zeros_like(g0)
for it in range(30):
    need = np.zeros(len(g0)); way = np.zeros_like(g0); short = 0; worst = 0
    for s in M.SHAPES:
        bv = M.body[0].copy(); gv = g0 + push
        if s != 'base':
            for i,d in M.bk.get(s,{}).items(): bv[i] += d
            for i,d in M.gk.get(s,{}).items(): gv[i] += d
        bn = M.H.vertex_normals(bv[None], M.tris)[0]
        tree = BVHTree.FromPolygons(gv.tolist(), M.gt)
        for v in cand:
            p = Vector(bv[v]); q, nf, fi, d = tree.find_nearest(p, 0.04)
            if q is None: continue
            t = [Vector(gv[k]) for k in M.gt[fi]]
            if M.intersect_point_tri(p, *t) is None: continue
            nf = Vector(nf)
            if nf.dot(Vector(bn[v])) < 0: nf = -nf
            gap = -(p - q).dot(nf); lack = CLEAR - gap
            if lack <= 2e-4: continue
            short += 1; worst = max(worst, lack)
            dist = np.linalg.norm(gv - np.array(q), axis=1)
            f = np.clip(1 - dist / BLEND, 0, 1); f = f*f*(3-2*f) * lack
            more = f > need
            need[more] = f[more]; way[more] = np.array(nf)
    print('round %d: %d short, worst %.4f' % (it, short, worst))
    if short == 0: break
    push += 0.7 * need[:, None] * way
mir = np.array([np.argmin(np.linalg.norm(g0 - g0[i]*[-1,1,1], axis=1)) for i in range(len(g0))])
pm = push[mir] * [-1,1,1]
push = np.where((np.linalg.norm(push,axis=1) >= np.linalg.norm(pm,axis=1))[:,None], push, pm)
m = np.linalg.norm(push, axis=1)
print('moved %d vertices (over 0.001), most %.4f cells; mirror pairs %.5f' % ((m > 1e-3).sum(), m.max(), np.abs(push - push[mir]*[-1,1,1]).max()))
np.save(out_npy, push)
i = 0; lines = []
for l in open(M.gpath):
    if l.startswith('v '):
        l = 'v %.5f %.5f %.5f\n' % tuple(g0[i] + push[i]); i += 1
    lines.append(l)
open(out_txt, 'w').writelines(lines)
