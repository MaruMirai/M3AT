# Rounds the ring of eight points round each bust peak of a chest-only diamond grid and places it in every shape key.
#
#   blender -b Models/v2body.blend --python anim_scripts/chest_grid.py -- <grid.blend> diamond --chest
#   blender -b <grid.blend> --python anim_scripts/chest_ring.py -- <out.blend> [--radius R] [--keep-angles]
#
# The peak is vertex 57 (the corner the four X cells share, where Female and Hulk push furthest forward) and its
# mirror. After the diamond grid it has four edges, to the midpoints of its four sides; those and the old X centres
# (72-75 and mirrors) make a ring of eight round it, the midpoints about half a cell out and the centres 0.7, a rounded
# square. Here the ring is laid out as a regular octagon (by default at their mean distance, the first point straight
# up from the peak) in the peak's tangent plane at rest, and in every key placed by a thin-plate spline through that
# key's own original points near the peak (the old X centres' places included, so a hand-sculpted bust is kept as
# data), as a function of their places in the tangent plane at rest. The peak and every other vertex stay put.
# UVs move with the points (the block's own linear map from the plane); weights are kept.
import bpy, bmesh, sys
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
OUT = argv[0]
RADIUS = float(argv[argv.index('--radius') + 1]) if '--radius' in argv else None
KEEP_ANGLES = '--keep-angles' in argv
ORIGINAL = 511          # vertices before chest_grid.py added its own
APEX_L = 57
CENTRES_L = [72, 73, 74, 75]
NEAR = 2.0              # rig units round the peak whose original points feed the spline
SMOOTH = 1e-3           # the spline's regularisation (0: through every point exactly)

ob = bpy.data.objects['Body']
me = ob.data
bm = bmesh.new(); bm.from_mesh(me)
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
uvl = bm.loops.layers.uv.active
names = list(bm.verts.layers.shape.keys())
layers = [bm.verts.layers.shape[n] for n in names]
co = np.array([v.co[:] for v in bm.verts])
keyco = {n: np.array([v[l][:] for v in bm.verts]) for n, l in zip(names, layers)}

def mirror(i):
    d = np.linalg.norm(co[:ORIGINAL] - co[i] * [-1, 1, 1], axis=1)
    assert d.min() < 1e-4, i
    return int(d.argmin())

def tps_fit(X, Y):
    # Thin-plate spline from 2D X to nD Y.
    n = len(X)
    r = np.linalg.norm(X[:, None] - X[None], axis=2)
    K = np.where(r > 0, r * r * np.log(np.maximum(r, 1e-12)), 0) + SMOOTH * np.eye(n)
    P = np.hstack([np.ones((n, 1)), X])
    A = np.block([[K, P], [P.T, np.zeros((3, 3))]])
    b = np.vstack([Y, np.zeros((3, Y.shape[1]))])
    w = np.linalg.solve(A, b)
    def f(Q):
        r = np.linalg.norm(Q[:, None] - X[None], axis=2)
        U = np.where(r > 0, r * r * np.log(np.maximum(r, 1e-12)), 0)
        return U @ w[:n] + np.hstack([np.ones((len(Q), 1)), Q]) @ w[n:]
    return f

def vnormal(P, i):
    n = np.zeros(3)
    for f in bm.verts[i].link_faces:
        a, b, c = (P[v.index] for v in f.verts)
        n += np.cross(b - a, c - a)
    return n / np.linalg.norm(n)

report = []
for side in ('L', 'R'):
    apex = APEX_L if side == 'L' else mirror(APEX_L)
    centres = CENTRES_L if side == 'L' else [mirror(c) for c in CENTRES_L]
    av = bm.verts[apex]
    mids = [e.other_vert(av).index for e in av.link_edges]
    assert len(mids) == 4 and all(m >= ORIGINAL for m in mids), (side, mids)
    ring = mids + centres
    # The peak's tangent frame at rest: up is the body's z laid into the plane; across is the other way.
    n = vnormal(co, apex)
    up = np.array([0, 0, 1.0]); up -= np.dot(up, n) * n; up /= np.linalg.norm(up)
    across = np.cross(n, up)
    def plane(P):
        d = P - co[apex]
        return np.stack([d @ across, d @ up], axis=-1)
    uv_ring = plane(co[ring])
    rad = np.linalg.norm(uv_ring, axis=1)
    ang = np.arctan2(uv_ring[:, 1], uv_ring[:, 0])
    R = RADIUS or rad.mean()
    if KEEP_ANGLES:
        new_ang = ang
    else:
        # Even angles, each point keeping its place in the order round the peak, the first midpoint straight up.
        order = np.argsort(ang)
        new_ang = np.empty(8)
        start = ang[order][np.argmin(np.abs(np.angle(np.exp(1j * (ang[order] - np.pi / 2)))))]
        k0 = int(np.argmin(np.abs(np.angle(np.exp(1j * (ang[order] - np.pi / 2))))))
        for k in range(8):
            new_ang[order[(k0 + k) % 8]] = np.pi / 2 + k * np.pi / 4 * (1 if side == 'L' else 1)
    target = np.stack([R * np.cos(new_ang), R * np.sin(new_ang)], axis=1)
    # Data: original points near the peak (the old X centres too, at their old places), never the new ones.
    near = [i for i in range(ORIGINAL) if np.linalg.norm(co[i] - co[apex]) < NEAR]
    X = plane(co[near])
    for name in names:
        Y = keyco[name][near]
        f = tps_fit(X, Y)
        P = f(target)
        for i, p in zip(ring, P):
            bm.verts[i][layers[names.index(name)]] = p
            if name == names[0]:
                pass
    f0 = tps_fit(X, co[near])
    P0 = f0(target)
    moved = np.linalg.norm(P0 - co[ring], axis=1)
    for i, p in zip(ring, P0):
        bm.verts[i].co = p
    # UVs: the block's linear map from the plane, fitted on the loops round the peak, applied to each moved point's shift.
    loops = [(l, l.vert.index) for f in av.link_faces for l in f.loops] + \
            [(l, l.vert.index) for i in ring for f in bm.verts[i].link_faces for l in f.loops]
    pts = np.array([plane(co[[vi]])[0] for _, vi in loops]); uvs = np.array([l[uvl].uv[:] for l, _ in loops])
    M, *_ = np.linalg.lstsq(np.hstack([pts, np.ones((len(pts), 1))]), uvs, rcond=None)
    for k, i in enumerate(ring):
        d = target[k] - uv_ring[k]
        for l in bm.verts[i].link_loops:
            l[uvl].uv = (np.array(l[uvl].uv[:]) + d @ M[:2])
    report.append('%s: peak %d, ring %s, radius %.3f (was %.3f-%.3f), moved at rest %.3f-%.3f, %d points in the spline'
                  % (side, apex, ring, R, rad.min(), rad.max(), moved.min(), moved.max(), len(near)))

bm.to_mesh(me); me.update()
# The Basis key is the rest place.
kb = me.shape_keys.key_blocks
for i in range(len(me.vertices)):
    kb[0].data[i].co = me.vertices[i].co
# Mirror check, every key.
P = np.array([v.co[:] for v in me.vertices])
mi = [int(np.linalg.norm(P - P[i] * [-1, 1, 1], axis=1).argmin()) for i in range(len(P))]
for k in kb:
    K = np.array([d.co[:] for d in k.data])
    print('MIRROR %-12s %.4f' % (k.name, np.abs(K[mi] * [-1, 1, 1] - K).max()))
for r in report:
    print('CHESTRING ' + r)
bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
