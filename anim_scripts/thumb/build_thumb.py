"""Blender: the v2 body with a separate thumb. The mitten's thumb nub (344-354 and its mirror) is rebuilt as a tube
standing off the palm: the hole the nub sat in (7 corners, wrist side to knuckle ring) -> a root ring at the thumb's
middle joint -> a ring half way along its last bone -> a tip point, 7 round, laid along two new thumb bones (thumb.X,
thumb.X.001, Maru's placing from pawnHumanRig_loopbody_lowcross_thumbtest.blend, which was fitted to this shorter hand).
The nub's own vertices are reused, so no old vertex changes its number; 4 are added a side (478-481 left, 482-485 right).
The clips already turn thumb.X and thumb.X.001 (the game rig has them), so the thumb curls in grips.
  blender -b Models/v2body.blend --python anim_scripts/thumb/build_thumb.py -- <out.blend> [k=v ...]
Settings (k=v): r1 r2 the rings' radii, at1 (along thumb.X) at2 (along thumb.X.001) tip (along thumb.X.001),
thenar (thumb.X's share in the hole's palm-side corners), w1 (thumb.X's share in the root ring, the rest .001),
web (0: the web between thumb and fingers reaches the knuckle ring, the nub's own hole; 1: Maru's 2026-12-02 ask, the
web one band further back, at the palm ring 309-316: a face closes 309-317-324-316 and the hole is 5 corners, zipped
to the thumb's 7-corner root ring)."""
import bpy, bmesh, sys, os, numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
out = os.path.abspath(args[0]); assert out != os.path.abspath(bpy.data.filepath), 'never over the file it opened'
P = dict(r1=0.21, r2=0.19, at1=0.9, at2=0.5, tip=1.12, thenar=0.3, w1=0.7, web=0)
for a in args[1:]:
    k, v = a.split('='); assert k in P, k; P[k] = float(v)

# Maru's thumb bones (thumbtest), left side; the right mirrored (x and roll negated).
BONES = {'thumb.L': ((8.276028633117676, 0.4650706350803375, 15.486370086669922), (8.619540214538574, 0.33496296405792236, 15.300057411193848), -1.9552350044250488, 'hand.L', False),
         'thumb.L.001': ((8.619540214538574, 0.33496296405792236, 15.300057411193848), (8.884313583374023, 0.3275410234928131, 15.036410331726074), -1.6505837440490723, 'thumb.L', True)}
NUB = list(range(344, 355))                      # the left nub, reused
HOLE = [309, 317, 324, 316, 437, 436, 435]       # the loop round it, in order
if P['web']: HOLE = [309, 316, 437, 436, 435]    # web back: 317-324 (the knuckle ring) closed off with the palm
CLOSE = [309, 317, 324, 316]                     # the face that closes it (web back only)
PALM = [309, 316, 437, 436, 435]                 # hole corners on the palm (not the knuckle ring): some thumb.X weight

rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; me = body.data
for o in list(bpy.context.selected_objects): o.select_set(False)
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')

# ---- bones
bpy.context.view_layer.objects.active = rig; rig.select_set(True); bpy.ops.object.mode_set(mode='EDIT'); eb = rig.data.edit_bones
for s, sx in (('L', 1), ('R', -1)):
    for n, (h, t, roll, par, conn) in BONES.items():
        n = n.replace('.L', '.' + s); assert n not in eb, n + ' already in the rig'
        b = eb.new(n); b.head = (h[0] * sx, h[1], h[2]); b.tail = (t[0] * sx, t[1], t[2]); b.roll = roll * sx
        b.parent = eb[par.replace('.L', '.' + s)]; b.use_connect = conn; b.use_deform = True
bpy.ops.object.mode_set(mode='OBJECT'); rig.select_set(False)
bh = {n: np.array(rig.data.bones[n].head_local) for n in rig.data.bones.keys() if n.startswith('thumb')}
bt = {n: np.array(rig.data.bones[n].tail_local) for n in rig.data.bones.keys() if n.startswith('thumb')}

# ---- the mesh's data before
V0 = np.array([v.co for v in me.vertices]); nv0 = len(V0)
keys = me.shape_keys.key_blocks; KD = {k.name: np.array([p.co for p in k.data]) - V0 for k in keys[1:]}
def mirror_of(i):
    d = np.linalg.norm(V0 - V0[i] * [-1, 1, 1], axis=1); j = int(d.argmin()); assert d[j] < 1e-4, (i, d[j]); return j
uv = me.uv_layers['UVMap'].data; UVsum = np.zeros((nv0, 2)); UVn = np.zeros(nv0)
for l in me.loops: UVsum[l.vertex_index] += uv[l.index].uv; UVn[l.vertex_index] += 1
UV0 = UVsum / np.maximum(UVn, 1)[:, None]

def unit(x): return x / np.linalg.norm(x)
def side(s):
    """Everything for one side: (reused + new vertex rows, their places, rings, weights, key moves)."""
    sx = 1 if s == 'L' else -1; mx = np.array([sx, 1, 1])
    nub = NUB if s == 'L' else [mirror_of(i) for i in NUB]; hole = HOLE if s == 'L' else [mirror_of(i) for i in HOLE]
    palm = PALM if s == 'L' else [mirror_of(i) for i in PALM]
    a, b, c = bh['thumb.' + s], bt['thumb.' + s], bt['thumb.%s.001' % s]
    H = V0[hole]; hc = H.mean(0)
    # The rings' corners: 7 ways round the thumb, the same for every ring so the tube doesn't twist. With a 7-corner hole,
    # one at each hole corner's angle; with the 5-corner one, evenly spaced from the first corner's, the same way round.
    ax0 = unit(unit(b - a) + unit(c - b))
    def flat(d, axis): return unit(d - (d @ axis) * axis)
    hd = [flat(p - hc, ax0) for p in H]
    if len(H) == 7: dirs = hd
    else:
        u = hd[0]; w = np.cross(ax0, u); sense = np.sign(sum(np.arctan2(np.cross(hd[k], hd[(k + 1) % len(hd)]) @ ax0, hd[k] @ hd[(k + 1) % len(hd)]) for k in range(len(hd))))
        dirs = [np.cos(t) * u + sense * np.sin(t) * w for t in np.arange(7) * 2 * np.pi / 7]
    def ring(centre, axis, r):
        axis = unit(axis); return np.array([centre + flat(d, axis) * r for d in dirs])
    T1 = ring(a + (b - a) * P['at1'], unit(b - a) + unit(c - b), P['r1'])
    T2 = ring(b + (c - b) * P['at2'], c - b, P['r2'])
    tip = b + (c - b) * P['tip']
    X = np.vstack([T1, T2, tip[None]])            # 15 places
    # key moves: each new place mapped into the old nub's frame (hole centre -> old tip), moved as the old vertices
    # nearest that mapped place were, turned from the old nub's line to the thumb's.
    old_tip = V0[nub[-1]]; o_ax = old_tip - hc; n_ax = tip - hc
    on, nn = np.linalg.norm(o_ax), np.linalg.norm(n_ax); ou, nu = o_ax / on, n_ax / nn
    v = np.cross(nu, ou); cth = nu @ ou; Kx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    Rn2o = np.eye(3) + Kx + Kx @ Kx / (1 + cth)   # turns the new line onto the old
    # A key's move is split in two: how it moves the hand as a whole (an affine fit over the hand's other vertices:
    # Babylimbs carries the whole hand 2 cells), applied to the thumb's own places, and what is left over in the nub
    # (Hands_Pig's own thumb shape), turned from the nub's line to the thumb's. Turning the whole move sent the
    # Babylimbs thumb off as a spike.
    src = nub + hole
    nubset = set(nub); handv = [i for i in range(nv0) if V0[i, 0] * sx > 7.3 and i not in nubset]
    A1 = np.c_[V0[handv], np.ones(len(handv))]
    Km = {}
    for k, D in KD.items():
        Aff = np.linalg.lstsq(A1, V0[handv] + D[handv], rcond=None)[0]   # 4x3: rest place -> keyed place
        res = V0[src] + D[src] - np.c_[V0[src], np.ones(len(src))] @ Aff   # the nub's own change
        M = []
        for p in X:
            d = p - hc; along = (d @ nu) / nn; q = hc + Rn2o @ (d - (d @ nu) * nu) + ou * along * on
            w = 1 / (np.linalg.norm(V0[src] - q, axis=1) + 1e-3) ** 2; w /= w.sum()
            M.append(np.append(p, 1) @ Aff - p + Rn2o.T @ (w @ res))
        Km[k] = np.array(M)
    Wt = [{'thumb.' + s: P['w1'], 'thumb.%s.001' % s: 1 - P['w1']}] * 7 + [{'thumb.%s.001' % s: 1.0}] * 8
    close = CLOSE if s == 'L' else [mirror_of(i) for i in CLOSE]
    return dict(nub=nub, hole=hole, palm=palm, X=X, K=Km, W=Wt, hc=hc, axis=unit(c - a), ax0=ax0, close=close)

S = {s: side(s) for s in 'LR'}

# ---- topology
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
for s in 'LR':
    nub = set(S[s]['nub'])
    for e in [e for e in bm.edges if e.verts[0].index in nub or e.verts[1].index in nub]: bm.edges.remove(e)
bm.verts.ensure_lookup_table()
for s in 'LR':
    new = [bm.verts.new(Vector(S[s]['X'][0])) for _ in range(4)]; bm.verts.index_update()
    S[s]['ids'] = S[s]['nub'] + [v.index for v in new]
bm.verts.ensure_lookup_table()
uvl = bm.loops.layers.uv['UVMap']
for s in 'LR':
    ids, X, hole = S[s]['ids'], S[s]['X'], S[s]['hole']
    for i, p in zip(ids, X): bm.verts[i].co = Vector(p)
    T1, T2, tip = ids[:7], ids[7:14], ids[14]
    if len(hole) == 7: faces = [(hole[k], hole[(k + 1) % 7], T1[(k + 1) % 7], T1[k]) for k in range(7)]
    else:   # zip the hole to the root ring by angle round the thumb: triangles, each step the loop whose next corner comes first
        ax, ctr = S[s]['ax0'], S[s]['hc']
        def angles(loop):
            d0 = np.array(bm.verts[loop[0]].co) - ctr; d0 -= (d0 @ ax) * ax; d0 /= np.linalg.norm(d0); w = np.cross(ax, d0); out = []
            for i in loop:
                d = np.array(bm.verts[i].co) - ctr; out.append(np.arctan2(d @ w, d @ d0) % (2 * np.pi))
            out = np.unwrap(out); return out if out[-1] > out[0] else -out
        ha, ta = angles(hole), angles(T1); ta = ta - ta[0] + ha[0]
        ha = list(ha) + [ha[0] + 2 * np.pi]; ta = list(ta) + [ta[0] + 2 * np.pi]; H_ = hole + hole[:1]; T_ = T1 + T1[:1]
        i = j = 0; faces = []
        while i < len(hole) or j < 7:
            if j < 7 and (i >= len(hole) or ta[j + 1] <= ha[i + 1]): faces.append((H_[i], T_[j + 1], T_[j])); j += 1
            else: faces.append((H_[i], H_[i + 1], T_[j])); i += 1
        faces.append(tuple(S[s]['close']))
    faces += [(T1[k], T1[(k + 1) % 7], T2[(k + 1) % 7], T2[k]) for k in range(7)] + [(T2[k], T2[(k + 1) % 7], tip) for k in range(7)]
    # wound outward: the hole's own winding gives the way round; check against the tube's outward direction
    hc = S[s]['hc']
    def outward(f):
        P_ = np.array([bm.verts[i].co for i in f]); n = np.cross(P_[1] - P_[0], P_[2] - P_[0]); m = P_.mean(0)
        ax = S[s]['axis']; rad = (m - hc) - ((m - hc) @ ax) * ax
        return n @ (rad if np.linalg.norm(rad) > 0.05 else ax)
    flip = sum(outward(f) for f in faces) < 0
    for f in faces:
        f = f[::-1] if flip else f
        F = bm.faces.new([bm.verts[i] for i in f])
        for l in F.loops:
            i = l.vert.index; j = i if i < nv0 else ids[10]   # a new vertex takes a reused one's UV (T2 and the tip)
            l[uvl].uv = UV0[j]
    S[s]['nf'] = len(faces)
# wound as their old neighbours: each shared edge run the other way (spread out from the old faces through the new ones)
bm.faces.ensure_lookup_table(); newf = set(bm.faces[-sum(S[s]['nf'] for s in 'LR'):]); done = set(f for f in bm.faces if f not in newf); flips = 0
def runs(f, a, b): return any(l.vert is a and l.link_loop_next.vert is b for l in f.loops)
while newf - done:
    moved = False
    for f in list(newf - done):
        for e in f.edges:
            o = [g for g in e.link_faces if g is not f and g in done]
            if o:
                a, b = e.verts
                if runs(f, a, b) == runs(o[0], a, b): f.normal_flip(); flips += 1
                done.add(f); moved = True; break
    assert moved, 'new faces not joined to the old'
print('THUMB flipped', flips)
bm.normal_update(); bm.to_mesh(me); bm.free(); me.update()

# ---- shape keys (to_mesh carried them for old vertices; the moved and new ones get theirs here)
for s in 'LR':
    ids, X = S[s]['ids'], S[s]['X']
    for i, p in zip(ids, X): keys[0].data[i].co = Vector(p)
    for k, M in S[s]['K'].items():
        for i, p, d in zip(ids, X, M): keys[k].data[i].co = Vector(p + d)

# ---- weights
deform = {b.name for b in rig.data.bones if b.use_deform}; G = body.vertex_groups
for s in 'LR':
    for i, w in zip(S[s]['ids'], S[s]['W']):
        for g in list(me.vertices[i].groups):
            if G[g.group].name in deform: G[g.group].remove([i])
        for n, x in w.items():
            if x > 1e-4: (G.get(n) or G.new(name=n)).add([i], x, 'REPLACE')
    th = G.get('thumb.' + s) or G.new(name='thumb.' + s)
    for i in S[s]['palm']:
        gs = [(G[g.group], g.weight) for g in me.vertices[i].groups if G[g.group].name in deform]
        for g, x in gs: g.add([i], x * (1 - P['thenar']), 'REPLACE')
        th.add([i], P['thenar'], 'REPLACE')

print('THUMB built', P, 'vertices', len(me.vertices), 'faces', len(me.polygons), 'triangles', sum(len(p.vertices) - 2 for p in me.polygons),
      'new L', S['L']['ids'][11:], 'R', S['R']['ids'][11:])
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
