"""What rides the head under Realistic and ShrinkHead, by the game's own rules: the joints and the head's middle (the
exporter's anchor rule on Body and Head together), hair (HairBuilder.Keys' rule: the head surface alone) as a shell
round the skull, and head wear with the weights it was exported with. A hard piece (hats, masks, glasses, helmets:
GARMENT_PROPS) takes Realistic from its bones' middles; any other (the hood) from the nearest skin, put back out to its
gap where that took it under, without the exporter's hanging and filling. ShrinkHead is as Source/EvenShrink.cs makes it.
Both are saved by the anchor rule (Realistic) and with the exact moves (Exact: the bones' own for a hard piece, the
head's move by the weight on its bone for a soft one).
  blender -b --factory-startup --python head_follow.py -- <garments folder> <out.npz> name:Exported:hard|soft ..."""
import bpy, sys, os, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'articulation'))
from lab import anchored, ROOT
a = sys.argv[sys.argv.index('--') + 1:]; folder, out, names = a[0], a[1], a[2:]
D = os.path.join(ROOT, 'Models/unused/realistic_6heads_data')
b, h, r = (np.load(os.path.join(D, f)) for f in ('base.npz', 'head.npz', 'realistic.npz'))
n = len(b['V']); V = np.concatenate([b['V'], h['V']]); T = np.concatenate([b['T'], h['T'] + n])
R = np.concatenate([r['D'], r['HD']]); S = np.concatenate([np.zeros_like(b['V']), h['key_ShrinkHead']])
up = r['HD'][0]; print('FOLLOW Realistic moves the head by', up.round(3), 'the same for every vertex to', np.abs(r['HD'] - up).max())
# the head's even shrink, as HeadScaleOf fits it
X = h['V']; Y = X + h['key_ShrinkHead']; x0, y0 = X.mean(0), Y.mean(0); sc = ((X - x0) * (Y - y0)).sum() / ((X - x0) ** 2).sum(); sh = y0 - sc * x0
print('FOLLOW even shrink to %.4f' % sc)
bones = [str(x) for x in b['bones']]
# (hard head wear, hats included, moves by the anchor at the head bone's middle: bone_anchors)
i = bones.index('spine.006'); mid = (b['M'][i][:3, 3] + b['tail'][i]) / 2
print('FOLLOW hard head wear, by the head bone\'s middle %s: Realistic off by %.3f' % (mid.round(2), np.linalg.norm(anchored(V, R, mid) - up)))
# joints and the head's middle (the exporter's: the middle of the head's box is close enough here)
for nme in ('spine.004', 'spine.005', 'spine.006'):
    i = bones.index(nme); p = b['M'][i][:3, 3]; want = r['heads'][i]
    print('FOLLOW joint %s: anchored off by %.3f; ShrinkHead moves it %.3f' % (nme, np.linalg.norm(p + anchored(V, R, p) - want), np.linalg.norm(anchored(V, S, p))))
for lab, p in (('box middle', (X.min(0) + X.max(0)) / 2), ('vertex mean', x0)):
    e = np.linalg.norm(anchored(V, R, p) - up); print('FOLLOW head middle (%s, %s): anchored Realistic off by %.3f; anchored ShrinkHead off its even shrink by %.3f'
        % (lab, p.round(2), e, np.linalg.norm(p + anchored(V, S, p) - (sc * p + sh))))
vec = lambda A: [Vector(v) for v in A]
def fit(points, rest, moved, tris, push):
    t0, t1 = BVHTree.FromPolygons(vec(rest), tris), BVHTree.FromPolygons(vec(moved), tris); A0, A1 = vec(rest), vec(moved); res = []
    for p in points:
        p = Vector(p); loc, _, ti, gap = t0.find_nearest(p); tri = tris[ti]
        q = p + barycentric_transform(loc, *[A0[i] for i in tri], *[A1[i] for i in tri]) - loc
        if push:
            l2, _, tj, _ = t1.find_nearest(q); x, y, z = (A1[i] for i in tris[tj]); nn = (y - x).cross(z - x).normalized()
            if nn.dot(q - l2) < 0: q = l2 + nn * gap   # (only what went under the skin)
        res.append(tuple(q))
    return np.array(res)
tl = [tuple(map(int, t)) for t in T]; hl = [tuple(map(int, t)) for t in h['T']]
c = X.mean(0); shell = c + (X - c) * 1.15
print('FOLLOW hair shell (head surface alone): Realistic off a plain move by', np.abs(fit(shell, X, X + r['HD'], hl, False) - shell - up).max())
J = dict(scale=sc, shift=sh)
CH = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons/Models/chibi")
deform = [l.split()[1] for l in open(os.path.join(CH, 'anim.txt')) if l.startswith('bone ')]
def middle(nme): k = bones.index(nme); return (b['M'][k][:3, 3] + b['tail'][k]) / 2
def anchored_move(nme): return anchored(V, R, middle(nme))
def exact_move(nme): k = bones.index(nme); return (r['heads'][k] + r['tails'][k]) / 2 - middle(nme)
for spec in names:
    nme, exported, kind = spec.split(':')
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    bpy.ops.import_scene.gltf(filepath=os.path.join(folder, nme + '.glb')); bpy.context.view_layer.update()
    o = max((o for o in bpy.data.objects if o.type == 'MESH'), key=lambda o: len(o.data.vertices)); me = o.data; me.calc_loop_triangles()
    sk = me.shape_keys; G = np.array([tuple(o.matrix_world @ (k.co)) for k in (sk.reference_key.data if sk else me.vertices)])
    # its weights, from its exported file, whose vertices are matched by place (game: -x, z, y, scaled and stood on the floor)
    L = [l.split() for l in open(os.path.join(CH, 'garment_%s.txt' % exported))]
    GV = np.array([[float(x) for x in l[1:4]] for l in L if l[0] == 'v']); ws = [l[1:] for l in L if l[0] == 'w']
    Q = np.stack([-G[:, 0], G[:, 2], G[:, 1]], 1)
    if np.ptp(GV[:, 2]) > 0 and abs(np.corrcoef(np.sort(Q[:, 2]), np.sort(GV[:, 2]))[0, 1]) < 0.999: Q[:, 2] *= -1
    best = None
    for flip in (1, -1):
        q = Q * [1, 1, flip]; k = np.linalg.norm(np.ptp(GV, 0)) / np.linalg.norm(np.ptp(q, 0)); q = q * k; q = q + (GV.min(0) + GV.max(0) - q.min(0) - q.max(0)) / 2
        d = np.linalg.norm(q[:, None] - GV[None], axis=2); e = d.min(1).max()
        if best is None or e < best[0]: best = (e, d.argmin(1))
    W = np.zeros((len(G), len(deform)))
    for v, j in enumerate(best[1]):
        for x in range(0, len(ws[j]), 2): W[v, int(ws[j][x])] += float(ws[j][x + 1])
    share = W[:, deform.index('spine.006')]
    used = [d for k, d in enumerate(deform) if W[:, k].max() > 1e-4]
    if kind == 'hard':
        F = G + sum(W[:, [deform.index(d)]] * anchored_move(d) for d in used); X_ = G + sum(W[:, [deform.index(d)]] * exact_move(d) for d in used)
    else:
        F = fit(G, V, V + R, tl, True); X_ = F + share[:, None] * (G + up - F)
    off = lambda P: np.linalg.norm(P - G - up, axis=1)
    top = share > 0.5
    print('FOLLOW %-17s %s, matched to %.5f cells, on the head %.2f to %.2f (%d of %d over half): those off the head by %.3f at most as exported, %.3f exact'
          % (nme, kind, best[0], share.min(), share.max(), top.sum(), len(G), off(F)[top].max(), off(X_)[top].max()))
    J[nme + '__rest'], J[nme + '__T'], J[nme + '__Realistic'], J[nme + '__Exact'] = G, np.array([tuple(x.vertices) for x in me.loop_triangles]), F, X_
    # ShrinkHead: the even shrink by the weight on the head; what is left over follows the skin, which for a hard one is its bones' share of nothing much
    J[nme + '__Shrink'] = share[:, None] * ((sc - 1) * G + sh) + (1 - share[:, None]) * (fit(G, V, V + S, tl, True) - G)
np.savez(out, **J)
