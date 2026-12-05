"""Slides the upper arm's two rings (the shoulder ring on the holding bones arm_ring_*, and the middle ring on arm_mid)
towards the shoulder, both arms, and saves a copy. Run on an Object Mode copy of Models/v2body.blend.
  blender -b <in.blend> --python move_rings.py -- <out.blend> f=<0..1> g=<0..1> k=<0..1> [pivot=1]
f: the shoulder ring's place between the armhole ring (0) and where it is now (1), per angle round the arm.
g: the middle ring's place between the (moved) shoulder ring (0) and elbow ring A (1); it is about 0.4 now.
k: the middle ring's share of the shoulder ring's weights (the rest arm_mid); 0.2 now.
Each moved vertex is put on a smooth curve (Catmull-Rom by length) through the four rings at its angle, so the rest
shape stays near the old one; each shape key's rings are put through the same construction from that key's own
places. arm_mid's head (its roll's pivot) goes onto the tube's middle at the moved ring, its line kept (pivot=0: left).
Rings are found by weights: the shoulder ring is the vertices wholly on arm_ring_*, the middle ring those on arm_mid,
ring A the elbow's ring that they join, the armhole the ring the shoulder ring joins on the body's side."""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; out = a[0]; opt = dict(x.split('=') for x in a[1:])
F, G, K = float(opt.get('f', 1)), float(opt.get('g', 0.4)), float(opt.get('k', 0.2)); PIV = opt.get('pivot', '1') == '1'
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; me = body.data
assert body.mode == 'OBJECT'
gn = [g.name for g in body.vertex_groups]; deform = {b.name for b in rig.data.bones if b.use_deform}
def wts(i): return {gn[g.group]: g.weight for g in me.vertices[i].groups if gn[g.group] in deform and g.weight > 0}
nb = {i: set() for i in range(len(me.vertices))}
for e in me.edges: nb[e.vertices[0]].add(e.vertices[1]); nb[e.vertices[1]].add(e.vertices[0])
def rings(s):
    sh = [i for i in range(len(me.vertices)) if wts(i) and all(n.startswith('arm_ring_') and n.endswith(s) for n in wts(i))]
    mid = [i for i in range(len(me.vertices)) if 'arm_mid.' + s in wts(i)]
    A = sorted({j for i in mid for j in nb[i]} - set(mid) - set(sh)); hole = sorted({j for i in sh for j in nb[i]} - set(mid) - set(sh))
    assert len(sh) == len(mid) == len(A) == len(hole) == 8, (s, len(sh), len(mid), len(A), len(hole))
    return hole, sh, mid, A
R = {s: rings(s) for s in 'LR'}
def frame(P, hole, sh, A):
    """The tube's line (the shoulder ring's centre to ring A's) and each place's (s, angle, radius) about it."""
    c0, c1 = P[sh].mean(0), P[A].mean(0); ax = (c1 - c0) / np.linalg.norm(c1 - c0)
    u = np.cross(ax, [0, 1.0, 0]); u /= np.linalg.norm(u); w = np.cross(ax, u)
    def cyl(p):
        d = p - c0; s = d @ ax; q = d - np.outer(s, ax); return s, np.arctan2(q @ w, q @ u), np.linalg.norm(q, axis=1)
    def back(s, t, r): return c0 + np.outer(s, ax) + np.outer(r * np.cos(t), u) + np.outer(r * np.sin(t), w)
    return cyl, back
def at(ring_s, ring_t, ring_r, t):
    """A ring's s and radius at angle t, by linear interpolation round it."""
    o = np.argsort(ring_t); tt = np.r_[ring_t[o] - 2 * np.pi, ring_t[o], ring_t[o] + 2 * np.pi]
    return np.interp(t, tt, np.tile(ring_s[o], 3)), np.interp(t, tt, np.tile(ring_r[o], 3))
def cr(p, x):
    """Catmull-Rom (centripetal by chord) through 4 points p [4, 2] at x in [0, 3] as a place along the polyline's
    knots 0..3, so x = 1 is p[1], x = 2 is p[2]."""
    k = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1) ** 0.5)]
    i = min(int(np.floor(x)), 2); f = x - i; tq = k[i] + f * (k[i + 1] - k[i])
    # pad with reflected end points so every span has four
    P = np.r_[[2 * p[0] - p[1]], p, [2 * p[3] - p[2]]]; Kn = np.r_[k[0] - (k[1] - k[0]), k, k[3] + (k[3] - k[2])]
    j = i + 1; t0, t1, t2, t3 = Kn[j - 1:j + 3]; p0, p1, p2, p3 = P[j - 1:j + 3]; t = tq
    A1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1; A2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
    A3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
    B1 = (t2 - t) / (t2 - t0) * A1 + (t - t0) / (t2 - t0) * A2; B2 = (t3 - t) / (t3 - t1) * A2 + (t - t1) / (t3 - t1) * A3
    return (t2 - t) / (t2 - t1) * B1 + (t - t1) / (t2 - t1) * B2
def place(P, s):
    """New places for the side's shoulder and middle rings in the coordinates P [V, 3]."""
    hole, sh, mid, A = R[s]; cyl, back = frame(P, hole, sh, A); C = {n: cyl(P[r]) for n, r in zip(('hole', 'sh', 'mid', 'A'), (hole, sh, mid, A))}
    new = {}
    for ring, idx in (('sh', sh), ('mid', mid)):
        for j, v in enumerate(idx):
            t = C[ring][1][j]; pts = np.array([at(*C[n], t) for n in ('hole', 'sh', 'mid', 'A')])   # (s, r) at this angle
            if ring == 'sh': x = F   # between the armhole (0) and the shoulder ring (1)
            else:
                # the moved shoulder ring's s here, then G of the way on to ring A, read off the curve by s
                s_sh = cr(pts, F)[0]; s_t = s_sh + G * (pts[3, 0] - s_sh)
                xs = np.linspace(0, 3, 601); ss = np.array([cr(pts, q)[0] for q in xs]); x = np.interp(s_t, ss, xs)
            s_new, r_new = cr(pts, x); new[v] = back(np.array([s_new]), np.array([t]), np.array([r_new]))[0]
    return new
V0 = np.array([tuple(v.co) for v in me.vertices])
moves = {}
for s in 'LR': moves.update(place(V0, s))
for v, p in moves.items(): me.vertices[v].co = p
if me.shape_keys:
    kbs = me.shape_keys.key_blocks
    for kb in kbs:
        P = np.array([tuple(d.co) for d in kb.data]); nw = {}
        for s in 'LR': nw.update(place(P, s))
        for v, p in nw.items(): kb.data[v].co = p
    for v, p in moves.items(): assert np.allclose(tuple(kbs[0].data[v].co), p, atol=1e-5)
print('MOVED', len(moves), 'most %.3f' % max(np.linalg.norm(p - V0[v]) for v, p in moves.items()))
# the middle ring's weights: K of the shoulder ring's, by angle between its two nearest, the rest arm_mid
for s in 'LR':
    hole, sh, mid, A = R[s]; P = np.array([tuple(v.co) for v in me.vertices]); cyl, _ = frame(P, hole, sh, A)
    _, tsh, _ = cyl(P[sh]); _, tmid, _ = cyl(P[mid])
    for j, v in enumerate(mid):
        d = (tsh - tmid[j] + np.pi) % (2 * np.pi) - np.pi; o = np.argsort(np.abs(d))[:2]; e = np.abs(d[o]); f = e[::-1] / e.sum()
        new = {'arm_mid.' + s: 1 - K}
        for jj, ff in zip(o, f):
            for b, w in wts(sh[jj]).items(): new[b] = new.get(b, 0) + K * ff * w
        for b in wts(v): body.vertex_groups[b].remove([v])
        for b, w in new.items():
            if w > 1e-4: body.vertex_groups[b].add([v], w, 'REPLACE')
if PIV:
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT'); eb = rig.data.edit_bones
    mw = body.matrix_world; rw = rig.matrix_world.inverted()
    for s in 'LR':
        from mathutils import Vector
        hole, sh, mid, A = R[s]; c = rw @ (mw @ Vector(tuple(np.array([tuple(me.vertices[v].co) for v in mid]).mean(0))))
        b = eb['arm_mid.' + s]; h, t = b.head.copy(), b.tail.copy(); L = (t - h).length; d = (t - h).normalized(); roll = b.roll
        nh = c - d * ((c - h).dot(d)); b.use_connect = False; b.head = nh; b.tail = nh + d * L; b.roll = roll
        print('PIVOT', s, tuple(round(x, 3) for x in h), '->', tuple(round(x, 3) for x in nh))
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED', out)
