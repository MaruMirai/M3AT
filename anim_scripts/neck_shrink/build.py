"""Gives the Body a ShrinkHead key that pulls the neck's top ring in just far enough to stay inside the shrunk head up to
SMAX (2026-12-09). The Head's key shrinks it evenly (0.562 at the whole key about a point near its bottom); the Body had
no such key, so past about 1.2 the neck's top came out under the jaw and round the back. Each top-ring vertex takes the
least share f of the head's own even shrink (towards the same point, so v + s*f*(k-1)*(v-c) at shrink s) that keeps it
MARGIN inside the head at every shrink up to SMAX; the ring below takes BELOW times its neighbours' share, to taper.
  blender -b Models/v2body.blend --python anim_scripts/neck_shrink/build.py -- <out.blend> [SMAX] [MARGIN] [BELOW]"""
import bpy, sys, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]
SMAX = float(argv[1]) if len(argv) > 1 else 1.6
MARGIN = float(argv[2]) if len(argv) > 2 else 0.04
BELOW = float(argv[3]) if len(argv) > 3 else 0.5
DEEP = float(argv[4]) if len(argv) > 4 else 0.15   # how far inside the head at no shrink a point of a face must be to be kept hidden
TOP = [23, 24, 88, 89, 90, 91, 227, 228, 229, 230]

B = bpy.data.objects['Body']; H = bpy.data.objects['Head']
hk = H.data.shape_keys.key_blocks
hb = np.array([v.co[:] for v in hk[0].data]); hd = np.array([v.co[:] for v in hk['ShrinkHead'].data]) - hb
A = np.zeros((len(hb) * 3, 4)); y = np.zeros(len(hb) * 3)
for i in range(3):
    A[i::3, 0] = hb[:, i]; A[i::3, 1 + i] = 1; y[i::3] = hb[:, i] + hd[:, i]
sol = np.linalg.lstsq(A, y, rcond=None)[0]; k = sol[0]; c = sol[1:] / (1 - k)
print("head fit: scale %.4f about %s" % (k, np.round(c, 3)))
polys = [tuple(p.vertices) for p in H.data.polygons]
steps = np.linspace(0.05, SMAX, 32)
trees = [BVHTree.FromPolygons([Vector(p) for p in hb + s * hd], polys) for s in steps]

def depth(tree, p):   # how far inside the head (negative: outside)
    loc, n, i, d = tree.find_nearest(Vector(p))
    return -(Vector(p) - loc).dot(n)

b = np.array([v.co[:] for v in B.data.shape_keys.key_blocks[0].data])
move = (k - 1) * (b - c)   # per unit of key, at f = 1
def ok(i, f):
    return all(depth(t, b[i] + s * f * move[i]) >= MARGIN for s, t in zip(steps, trees))
share = np.zeros(len(b))
for i in TOP:
    lo, hi = 0.0, 1.0
    if ok(i, 0.0):
        hi = 0.0
    for _ in range(20):
        if hi == 0.0: break
        mid = (lo + hi) / 2
        if ok(i, mid): hi = mid
        else: lo = mid
    share[i] = hi
    print("top %d: share %.3f (moves %.3f at the whole key)" % (i, hi, hi * np.linalg.norm(move[i])))
# the ring below: neighbours of the top ring not in it, above z 19.9
me = B.data
nb = {}
for e in me.edges:
    a, bb = e.vertices
    nb.setdefault(a, set()).add(bb); nb.setdefault(bb, set()).add(a)
below = sorted({j for i in TOP for j in nb[i] if j not in TOP and b[j, 2] > 19.9})
for j in below:
    near = [share[i] for i in nb[j] if i in TOP]
    share[j] = BELOW * (sum(near) / len(near))
    print("below %d (z %.2f): share %.3f" % (j, b[j, 2], share[j]))
# Then the rule for the surface, not just the vertices: every point of the neck's faces near the top that is hidden in
# the head with none of the key stays hidden at every shrink up to SMAX (the head's underside is hollowed, so faces
# between vertices inside it could still cross it). Points on the faces are sampled; each face with a point showing
# gives its vertices a little more share until none does.
cand = set(TOP) | set(below) | {24}
faces = [list(p.vertices) for p in me.polygons if all(v in cand for v in p.vertices)]
bary = [(a / 4, bb / 4, 1 - a / 4 - bb / 4) for a in range(5) for bb in range(5 - a)]
tree0 = BVHTree.FromPolygons([Vector(p) for p in hb], polys)
samples = []   # (face's vertices, weights) of points hidden at shrink 0
for f in faces:
    for t in range(1, len(f) - 1):
        tri = (f[0], f[t], f[t + 1])
        for w in bary:
            p = sum(w[q] * b[tri[q]] for q in range(3))
            if depth(tree0, p) >= DEEP:
                samples.append((tri, w))
print("%d hidden points on %d faces" % (len(samples), len(faces)))
for rnd in range(200):
    bad = set()
    for tri, w in samples:
        for s, t in zip(steps, trees):
            p = sum(w[q] * (b[tri[q]] + s * share[tri[q]] * move[tri[q]]) for q in range(3))
            if depth(t, p) < 0.0:
                bad.update(tri)
                break
    if not bad:
        break
    for v in bad:
        share[v] = min(1.0, share[v] + 0.02)
print("surface rule: %d rounds, %d vertices still showing" % (rnd, len(bad)))
for i in sorted(cand):
    print("  %d (z %.2f): share %.3f" % (i, b[i, 2], share[i]))
key = B.shape_key_add(name="ShrinkHead", from_mix=False)
for i in range(len(b)):
    key.data[i].co = Vector(b[i] + share[i] * move[i])
key.slider_max = 2.0
# report: outside depth of top ring at a few shrinks
for s in [1.0, 1.2, 1.4, 1.6]:
    t = BVHTree.FromPolygons([Vector(p) for p in hb + s * hd], polys)
    worst = min(depth(t, b[i] + s * share[i] * move[i]) for i in TOP)
    print("shrink %.1f: top ring's least depth inside the head %.3f" % (s, worst))
bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
print("saved", OUT)
