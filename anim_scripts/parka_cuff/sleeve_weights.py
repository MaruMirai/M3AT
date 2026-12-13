# The Parka's sleeves on the body's weights: each sleeve vertex takes the weights of the nearest point on the body at rest
# (the triangle and the place on it, blended from its corners' weights), as export_frames.write_garment gives every
# garment not in KEEP_WEIGHTS, so the sleeve bends exactly as the skin under it. The barrel (the largest piece, by place)
# keeps its own weights, which keep its hem from tearing between the legs; so does the sleeve's root (ARM, below). The export does the same from the property
# body_weight_pieces (GARMENT_PROPS['Parka']); this writes it into a chibi folder's garment file without an export.
#   blender -b --python anim_scripts/parka_cuff/sleeve_weights.py -- <garment_Parka.txt in> <out> [--report]
import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import hide_edges as H
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc
# The sleeve's root starts inside the barrel, on the skin by the armpit and chest, whose weights are the trunk's: on them
# the root would stay with the chest as the arm lifts, stretching the sleeve into a web (Maru turned that down in the
# joined parka). So a vertex takes the body's weights by how much of them is the arm's (ARM bones): all of them from
# ARM_FULL, its own below ARM_FROM, eased between.
ARM = ('upper_arm', 'forearm', 'hand', 'thumb', 'fore_', 'wrist_half', 'arm_', 'elbow_')
ARM_FROM, ARM_FULL = 0.5, 0.95
# A cuff following the hand (half the wrist's skin is the hand's) closes onto the wrist on the inside of a bend; on the
# forearm alone it stays put as the hand bends, as a real cuff does. Over 1200 poses with the rig's helpers
# (posed_rig.py), arm skin through the sleeve in 286 poses on the skin's weights, 118 with this.
CUFF_ON_FOREARM = True
src, dst = sys.argv[sys.argv.index('--') + 1:][:2]
REPORT = '--report' in sys.argv
C = os.path.dirname(os.path.abspath(src))
body = H.read_piece(os.path.join(C, 'skin.txt'))
names = [l.split()[1] for l in open(os.path.join(C, 'anim.txt')) if l.startswith('bone ')]
bv, bt = body[0], [tuple(int(x) for x in t) for t in body[1]]
bwl = [[] for _ in bv]
for i, b, w in zip(*body[2]): bwl[int(i)].append((int(b), float(w)))
tree = BVHTree.FromPolygons(bv.tolist(), bt)
lines = open(src).readlines()
gv = np.array([[float(x) for x in l.split()[1:4]] for l in lines if l.startswith('v ')])
gf = [[int(x) for x in l.split()[1:4]] for l in lines if l.startswith('f ')]
# pieces by place (texture seam copies as one)
place = {}; pid = [place.setdefault(tuple(np.round(p, 5)), len(place)) for p in gv]
par = list(range(len(place)))
def find(a):
    while par[a] != a: par[a] = par[par[a]]; a = par[a]
    return a
for t in gf:
    par[find(pid[t[0]])] = find(pid[t[1]]); par[find(pid[t[1]])] = find(pid[t[2]])
comp = np.array([find(pid[i]) for i in range(len(gv))])
sizes = {k: int((comp == k).sum()) for k in set(comp)}
barrel = max(sizes, key=sizes.get)
def body_weights(p):
    loc, nrm, ti, dist = tree.find_nearest(Vector(p))
    tri = bt[ti]
    bar = poly_3d_calc([Vector(bv[i]) for i in tri], loc)
    ws = {}
    for i, t in zip(tri, bar):
        for b, w in bwl[i]: ws[b] = ws.get(b, 0.0) + w * t
    ws = [(b, w) for b, w in ws.items() if w > 1e-4]
    tot = sum(w for _, w in ws)
    return [(b, w / tot) for b, w in sorted(ws, key=lambda x: -x[1])], dist
out, vi, changed, kept, blended = [], 0, [], 0, []
for l in lines:
    if l.startswith('w '):
        if comp[vi] != barrel:
            old = l.split()[1:]
            old = [(int(b), float(w)) for b, w in zip(old[::2], old[1::2])]
            new, dist = body_weights(gv[vi])
            share = sum(w for b, w in new if b < len(names) and names[b].startswith(ARM))
            a = min(1.0, max(0.0, (share - ARM_FROM) / (ARM_FULL - ARM_FROM)))
            a = a * a * (3 - 2 * a)
            if a < 1:
                mix = {b: (1 - a) * w for b, w in old}
                for b, w in new: mix[b] = mix.get(b, 0.0) + a * w
                new = sorted(((b, w) for b, w in mix.items() if w > 1e-4), key=lambda x: -x[1])
                kept += a < 1e-3
                blended.append(a)
            # The cuff rides the forearm: the hand's and thumb's share goes to wrist_half (CUFF_ON_FOREARM).
            if CUFF_ON_FOREARM:
                moved = {}
                for b, w in new:
                    n = names[b] if b < len(names) else ''
                    if n.startswith(('hand.', 'thumb.')):
                        b = names.index('wrist_half.' + n.split('.')[1])
                    moved[b] = moved.get(b, 0.0) + w
                new = sorted(moved.items(), key=lambda x: -x[1])
            changed.append((vi, old, new, dist))
            l = 'w ' + ' '.join('%d %.5f' % bw for bw in new) + '\n'
        vi += 1
    out.append(l)
open(dst, 'w').writelines(out)
print('SLEEVES %d vertices of %d pieces (barrel %d kept) take the body\'s weights: %d of them blended with their own by the arm\'s share, %d wholly their own' % (len(changed), len(sizes) - 1, sizes[barrel], len(blended), kept))
if REPORT:
    # along the left sleeve, by distance from the shoulder: old and new top bones
    sh = bv[[i for i in range(len(bv)) if bwl[i] and names[max(bwl[i], key=lambda x: x[1])[0]] == 'upper_arm.L']].mean(0)
    rows = sorted([c for c in changed if gv[c[0]][0] < 0], key=lambda c: np.linalg.norm(gv[c[0]] - sh))
    fmt = lambda ws: ', '.join('%s %.2f' % (names[b] if b < len(names) else 'none', w) for b, w in ws[:3])
    seen = set()
    for vi, old, new, dist in rows:
        k = tuple(np.round(gv[vi], 4))
        if k in seen: continue
        seen.add(k)
        if len(seen) % 4: continue
        print('  v%-4d off skin %.3f  old: %-48s new: %s' % (vi, dist, fmt(sorted(old, key=lambda x: -x[1])), fmt(new)))
