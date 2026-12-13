# For each garment with opens lines: the drawn skin through or near it at rest per body shape, what a rest-shape tuck of the
# skin (pulled in to CLEAR under it, as TuckUnder.cs does for inner garments) would move, and the skin crossing it posed
# (base and Hulk, every 4th clip, every 6th frame) before and after such a tuck. Posed, each skin point is checked
# against the same spot of cloth it was under at rest (triangle and place on it), so hands beside a coat don't count.
# Bone moves in the body keys (db lines) are left out. Writes OUT_JSON (survey.json).
#   blender -b --python anim_scripts/parka_cuff/survey.py -- [Garment ...]
# For each garment with opens: drawn skin through or near it at rest per shape (what a rest tuck of the skin would fix),
# and posed crossings before and after such a tuck (base and Hulk shapes, a sample of clips).
import sys, os, json, numpy as np
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts')
import hide_edges as H
from mathutils import Vector
from mathutils.geometry import intersect_point_tri
from mathutils.bvhtree import BVHTree
C = "/home/t/Programs/rimworld/M3AT/M3AT: Maru's 3D Animated Toons/Models/chibi"
CLEAR, MOST, REACH, DEEP = 0.012, 0.06, 0.04, 0.002
SHAPES = ['base','Male','Female','Hulk','Fat','Thin']
POSE_SHAPES = ['base', 'Hulk']
def keys(path):
    out, cur = {}, None
    for l in open(path):
        w = l.split()
        if not w: continue
        if w[0] == 'key': cur = out.setdefault(w[1], {})
        elif w[0] == 'd' and cur is not None: cur[int(w[1])] = np.array([float(x) for x in w[2:5]])
        elif w[0] != 'd': cur = None
    return out
body = H.read_piece(os.path.join(C, 'skin.txt')); bk = keys(os.path.join(C, 'skin.txt'))
tris = np.array(body[1])
rest, clips = H.read_anim(C, 6)
clips = clips[::4]
names = [l.split()[1] for l in open(os.path.join(C,'anim.txt')) if l.startswith('bone ')]
bw = H.weight_matrix(len(body[0]), body[2], len(rest))
mats = [(n, H.bone_rows(rest, f)) for n, _, f in clips]
def keyed(base, k, s):
    out = base.copy()
    if s != 'base':
        for i, d in k.get(s, {}).items(): out[i] += d
    return out
def gaps(bv, bn, gv, gt, cand):
    """{v: (gap, way into the garment)} for skin under or through a garment triangle it projects into."""
    tree = BVHTree.FromPolygons(gv.tolist(), gt); res = {}
    for v in cand:
        p = Vector(bv[v]); q, nf, fi, d = tree.find_nearest(p, REACH)
        if q is None: continue
        if intersect_point_tri(p, *[Vector(gv[k]) for k in gt[fi]]) is None: continue
        nf = Vector(nf)
        if nf.dot(Vector(bn[v])) < 0: nf = -nf
        a, b, c = [np.array(gv[k]) for k in gt[fi]]
        T = np.array([b - a, c - a]).T; uv = np.linalg.lstsq(T, np.array(q) - a, rcond=None)[0]
        res[v] = (-(p - q).dot(nf), np.array(nf), fi, np.array([1 - uv.sum(), uv[0], uv[1]]))
    return res
only = sys.argv[sys.argv.index('--')+1:]
report = {}
for f in sorted(os.listdir(C)):
    if not f.startswith('garment_') or not f.endswith('.txt'): continue
    path = os.path.join(C, f)
    opens = {int(x) for l in open(path) if l.startswith('opens ') for x in l.split()[1:]}
    if not opens: continue
    name = f[8:-4]
    if only and name not in only: continue
    g = H.read_piece(path); gk = keys(path)
    hidden = set(g[3]) - opens
    gt = [tuple(int(x) for x in t) for t in g[1]]
    gw = H.weight_matrix(len(g[0]), g[2], len(rest))
    cand = sorted({int(v) for i in range(len(tris)) if i not in hidden for v in tris[i]})
    r = {'rest': {}, 'posed': {}}
    for s in SHAPES:
        bv = keyed(body[0], bk, s); gv = keyed(g[0], gk, s); bn = H.vertex_normals(bv[None], tris)[0]
        gs = gaps(bv, bn, gv, gt, cand)
        need = {v: min(CLEAR - gp, MOST) for v, (gp, w, _, _) in gs.items() if gp < CLEAR}
        r['rest'][s] = {'through': sum(1 for gp, _, _, _ in gs.values() if gp < 0), 'deepest': round(float(min([gp for gp, _, _, _ in gs.values()] + [0])), 4),
                        'pulled': len(need), 'most_pull': round(float(max(need.values(), default=0)), 4),
                        'over_0.03': sum(1 for x in need.values() if x > 0.03)}
        if s not in POSE_SHAPES: continue
        tucked = bv.copy()
        for v, x in need.items(): tucked[v] = bv[v] - gs[v][1] * x
        for label, src in (('before', bv), ('after', tucked)):
            crossed_v, crossed_clips, worst = set(), 0, 0.0
            for cn, m in mats:
                bp = H.posed(bw, src, m); gp = H.posed(gw, gv, m); bnp = H.vertex_normals(bp, tris)
                hit = False
                ids = [v for v in gs if gs[v][0] > -MOST]
                if not ids: continue
                ft = np.array([gt[gs[v][2]] for v in ids]); bar = np.array([gs[v][3] for v in ids]); vi = np.array(ids)
                corners = gp[:, ft]                                   # frames x n x 3 x 3
                q = np.einsum('fnkj,nk->fnj', corners, bar)
                fn = np.cross(corners[:, :, 1] - corners[:, :, 0], corners[:, :, 2] - corners[:, :, 0])
                fn /= np.maximum(np.linalg.norm(fn, axis=2, keepdims=True), 1e-12)
                sk = bnp[:, vi]
                fn *= np.sign(np.einsum('fnj,fnj->fn', fn, sk))[..., None]
                gap = np.einsum('fnj,fnj->fn', q - bp[:, vi], fn)
                bad = gap < -DEEP
                if bad.any():
                    hit = True; crossed_v.update(int(x) for x in vi[bad.any(0)]); worst = min(worst, float(gap.min()))
                crossed_clips += hit
            r['posed'].setdefault(s, {})[label] = {'clips': crossed_clips, 'verts': len(crossed_v), 'worst': round(float(worst), 4)}
    report[name] = r
    print('SURVEY', name, json.dumps(r), flush=True)
json.dump(report, open(os.environ.get('OUT_JSON', 'survey.json'), 'w'), indent=1)
print('SURVEY clips sampled', len(mats))
