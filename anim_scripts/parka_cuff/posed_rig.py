# Drawn skin against a garment in poses with the rig's helper bones as Blender's live rig poses them (rigcheck's
# reference.py output: every deforming bone's skin matrix, game space), for garment files to compare (same garment,
# other weights). Each drawn skin point within REACH of a garment triangle it projects into at rest is checked against
# the same spot of cloth (triangle and place on it) in every pose; also how far the garment's edges stretch.
#   blender -b --python anim_scripts/parka_cuff/posed_rig.py -- <chibi folder> <rigposes.txt> <garment file> ...
import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import hide_edges as H
from mathutils import Vector
from mathutils.geometry import intersect_point_tri
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index('--') + 1:]
C, posefile, garments = a[0], a[1], a[2:]
REACH, DEEP = 0.06, 0.002
names = [l.split()[1] for l in open(os.path.join(C, 'anim.txt')) if l.startswith('bone ')]
nb = len(names)
labels, mats, cur = [], [], None
for l in open(posefile):
    if l.startswith('pose '):
        if '#strained' in l: cur = None; continue
        cur = np.zeros((nb + 1, 3, 4)); cur[nb, :, :3] = np.eye(3); mats.append(cur); labels.append(l.split()[1])
    elif l.startswith('out ') and cur is not None:
        p = l.split(); cur[int(p[1])] = np.array([float(x) for x in p[2:]]).reshape(3, 4)
M = np.array(mats)
body = H.read_piece(os.path.join(C, 'skin.txt'))
tris = np.array(body[1])
bw = H.weight_matrix(len(body[0]), body[2], nb)
bp_all = H.posed(bw, body[0], M); bn_all = H.vertex_normals(bp_all, tris)
print('poses', len(M))
for path in garments:
    g = H.read_piece(path)
    opens = {int(x) for l in open(path) if l.startswith('opens ') for x in l.split()[1:]}
    hidden = set(g[3]) - opens
    gt = [tuple(int(x) for x in t) for t in g[1]]
    gw = H.weight_matrix(len(g[0]), g[2], nb)
    drawn = sorted({int(v) for i in range(len(tris)) if i not in hidden for v in tris[i]})
    bn0 = H.vertex_normals(body[0][None], tris)[0]
    tree = BVHTree.FromPolygons(g[0].tolist(), gt)
    ids, ft, bar, rest_gap = [], [], [], []
    for v in drawn:
        p = Vector(body[0][v]); q, nf, fi, d = tree.find_nearest(p, REACH)
        if q is None or intersect_point_tri(p, *[Vector(g[0][k]) for k in gt[fi]]) is None: continue
        A, B, Cc = [g[0][k] for k in gt[fi]]
        uv = np.linalg.lstsq(np.array([B - A, Cc - A]).T, np.array(q) - A, rcond=None)[0]
        nf = Vector(nf); nf = nf if nf.dot(Vector(bn0[v])) > 0 else -nf
        ids.append(v); ft.append(gt[fi]); bar.append([1 - uv.sum(), uv[0], uv[1]]); rest_gap.append(-(p - q).dot(nf))
    ids, ft, bar = np.array(ids), np.array(ft), np.array(bar)
    gp = H.posed(gw, g[0], M)
    corners = gp[:, ft]
    q = np.einsum('fnkj,nk->fnj', corners, bar)
    fn = np.cross(corners[:, :, 1] - corners[:, :, 0], corners[:, :, 2] - corners[:, :, 0])
    fn /= np.maximum(np.linalg.norm(fn, axis=2, keepdims=True), 1e-12)
    sk = bn_all[:, ids]
    fn *= np.sign(np.einsum('fnj,fnj->fn', fn, sk))[..., None]
    gap = np.einsum('fnj,fnj->fn', q - bp_all[:, ids], fn)
    bad = gap < -DEEP
    # edges' stretch: posed length over rest length
    e = np.array(sorted({tuple(sorted((t[i], t[(i + 1) % 3]))) for t in gt for i in range(3)}))
    rl = np.linalg.norm(g[0][e[:, 0]] - g[0][e[:, 1]], axis=1)
    keep = rl > 1e-5
    st = np.linalg.norm(gp[:, e[keep, 0]] - gp[:, e[keep, 1]], axis=2) / rl[keep]
    print('== %s: %d skin points tracked; through (>%.3f) in %d of %d poses, %d points ever; worst %.4f; mean depth when through %.4f'
          % (os.path.basename(os.path.dirname(path)) + '/' + os.path.basename(path), len(ids), DEEP, bad.any(1).sum(), len(M), bad.any(0).sum(),
             gap.min(), -gap[bad].mean() if bad.any() else 0))
    print('   edge stretch: 99th pct %.3f, max %.3f; squash min %.3f' % (np.percentile(st.max(1), 99), st.max(), st.min()))
    by = {}
    for j in np.where(bad.any(0))[0]:
        n = names[int(np.argmax(bw[ids[j]]))]
        by.setdefault(n, [0, 0.0]); by[n][0] += 1; by[n][1] = min(by[n][1], gap[:, j].min())
    print('   by bone: ' + ', '.join('%s %d (%.3f)' % (k, x[0], x[1]) for k, x in sorted(by.items(), key=lambda t: t[1][1])))
    ARM = ('upper_arm', 'forearm', 'hand', 'thumb', 'fore_', 'wrist_half', 'arm_', 'elbow_')
    arm = np.array([names[int(np.argmax(bw[v]))].startswith(ARM) for v in ids])
    if arm.any():
        ab = bad[:, arm]
        print('   arm skin: %d points tracked; through in %d poses (%d deeper than 0.01), point-poses %d, worst %.4f'
              % (arm.sum(), ab.any(1).sum(), (gap[:, arm] < -0.01).any(1).sum(), ab.sum(), gap[:, arm].min()))
    if os.environ.get('DUMP_ARM'):
        for j in np.where(arm & (gap < -0.01).any(0))[0]:
            f = int(np.argmin(gap[:, j]))
            print('     v%d %-13s rest %+.3f  deep>0.01 in %d poses, worst %.3f (%s)' % (ids[j], names[int(np.argmax(bw[ids[j]]))], rest_gap[j], (gap[:, j] < -0.01).sum(), gap[f, j], labels[f]))
    worst = np.argsort(gap.min(1))[:6]
    print('   worst poses: ' + ', '.join('%s %.3f' % (labels[f], gap[f].min()) for f in worst))
