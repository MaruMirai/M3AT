"""Blender: the arm's roll helpers and its two new rings, both sides (armroll.py says what each helper does).
  blender -b <v2 file> --python build_arm.py -- <out.blend> <weights.npz>   (variants.save's; never over its input)
A ring is cut across the bare forearm and one across the upper arm, on the edges along the arm, so the rest shape,
every shape key and the UVs stay as they are along those edges; their vertices are added after the old ones, which
keep their numbers. Bones a side (.L/.R):
  arm_probe     no deform; a child of upper_arm, copies the wrist's place: which way the forearm points
  arm_bend      no deform; location x the roll that turns the elbow's hinge to face the bend (radians), y the bend (degrees)
  arm_hinge     no deform; upper_arm rolled by that
  fore_line     no deform; a child of it, tracks the wrist: the forearm's line with none of its roll
  fore_probe    no deform; a child of it, copies fore_twist's turn: its roll on that line is all the skin has to take
  arm_share     no deform; location x that roll (crossing over before it jumps), y the share of it the upper arm takes,
                z the upper arm's ring's own roll less the upper arm's
  arm_even      no deform; location x the part of its own roll on the shoulder the elbow gives back when straight
  arm_roll      deforms; arm_hinge rolled by that part as well (the elbow's back, elbow_half's parent)
  fore_free     no deform; fore_line rolled by it too: what elbow_half goes half way to
  fore_roll     deforms; the forearm's ring: fore_free rolled by its share of what's left
  arm_mid       deforms; the upper arm's ring
elbow_half and elbow_ref now hang from arm_roll, and wrist_half from fore_twist (so it is the wrist's bend alone).
Sliders on the rig: arm_hinge_turn (1; 0 for no turning to the hinge), roll_up_straight, roll_up_bent (the upper arm's share), roll_even.
push_cap comes down to 0.8 from 1.5, so a hard bend's crease stays short of the new rings."""
import bpy, bmesh, sys, os, numpy as np
from mathutils import Vector, kdtree
out, fit = sys.argv[sys.argv.index('--') + 1:][:2]; fit = np.load(fit); out = os.path.abspath(out)
assert out != os.path.abspath(bpy.data.filepath), 'never over the file it opened'
body = bpy.data.objects['Body']; me = body.data; rig = bpy.data.objects['metarig']; mw = body.matrix_world
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
assert 'arm_roll.L' not in rig.data.bones, 'already built'
F = Vector((-1, 1, 1)); flip = lambda n: n.replace('.L', '.R')   # (hand.L.001 too, not only names ending in .L)
side = lambda p, s: Vector(p) if s == 'L' else Vector(p) * F
def tree():
    kd = kdtree.KDTree(len(me.vertices))
    for v in me.vertices: kd.insert(mw @ v.co, v.index)
    kd.balance(); return kd
kd = tree()
def at(p, s):
    c, i, d = kd.find(side(p, s)); assert d < 1e-4, (tuple(p), s, d); return i

# ---- the rings
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); n0 = len(bm.verts); old = list(bm.verts); shapes = [bm.verts.layers.shape[k] for k in bm.verts.layers.shape.keys()]
dl = bm.verts.layers.deform.active; uvs = [bm.loops.layers.uv[k] for k in bm.loops.layers.uv.keys()]; split = 0.0
for s in 'LR':
    for A, B, t in ((fit['low'], fit['wrist'], float(fit['ts'][0])), (fit['upper'], fit['ringa'], float(fit['us'][0]))):
        A, B = [old[at(p, s)] for p in A], [old[at(p, s)] for p in B]; sa, sb = set(A), set(B); new = []
        faces = [f for f in {f for v in A for f in v.link_faces} if set(f.verts) <= sa | sb and not set(f.verts) <= sa and not set(f.verts) <= sb]
        assert len(faces) == 16 and all(len(f.verts) == 3 for f in faces), len(faces)
        for a, b in zip(A, B):
            v = bm.verts.new(a.co.lerp(b.co, t)); v.normal = a.normal.lerp(b.normal, t)
            for l in shapes: v[l] = a[l].lerp(b[l], t)
            for g in set(a[dl].keys()) & set(b[dl].keys()): v[dl][g] = (1 - t) * a[dl][g] + t * b[dl][g]
            new.append(v)
        for j in range(8):
            k = (j + 1) % 8; col = [f for f in faces if set(f.verts) <= {A[j], A[k], B[j], B[k]}]; assert len(col) == 2
            by = {}   # each edge along the arm's UVs, from the face of this column that has it
            for c in (j, k):
                f = next(f for f in col if A[c] in f.verts and B[c] in f.verts); L = {l.vert: l for l in f.loops}; ua, ub = [L[A[c]][l].uv.copy() for l in uvs], [L[B[c]][l].uv.copy() for l in uvs]
                by[A[c]], by[B[c]], by[new[c]] = ua, ub, [x.lerp(y, t) for x, y in zip(ua, ub)]
            for f in col:
                for l in f.loops: split = max([split] + [(l[u].uv - x).length for u, x in zip(uvs, by[l.vert])])
            f = next(f for f in col if A[j] in f.verts and A[k] in f.verts); vs = list(f.verts); fwd = vs[(vs.index(A[j]) + 1) % 3] is A[k]; diag = B[k] in f.verts
            for p, q in ((A, new), (new, B)):
                for tri in (((p[j], p[k], q[k]), (p[j], q[k], q[j])) if diag else ((p[j], p[k], q[j]), (p[k], q[k], q[j]))):
                    nf = bm.faces.new(tri if fwd else tri[::-1], f)
                    for l in nf.loops:
                        for u, x in zip(uvs, by[l.vert]): l[u].uv = x
        bmesh.ops.delete(bm, geom=faces, context='FACES_ONLY')
        for a, b in zip(A + B, B + A):   # no edge is left loose
            for e in list(a.link_edges):
                if not e.link_faces: bm.edges.remove(e)
assert all(len(e.link_faces) == 2 for e in bm.edges), 'not closed'
bm.to_mesh(me); bm.free(); me.update(); kd = tree(); print('RINGS %d -> %d vertices, %d faces; UVs of a column disagree by at most %.5f' % (n0, len(me.vertices), len(me.polygons), split))

# ---- the bones
bpy.context.view_layer.objects.active = rig; rig.hide_set(False); rig.select_set(True); mirror = rig.data.use_mirror_x; rig.data.use_mirror_x = False
bpy.ops.object.mode_set(mode='EDIT'); eb = rig.data.edit_bones; info = {}
rot = rig.matrix_world.to_3x3().inverted(); iw = rig.matrix_world.inverted()
for s in 'LR':
    ua, fo = eb['upper_arm.' + s], eb['forearm.' + s]
    def new(n, like, head, parent, dfm=False, ln=0.3):
        b = eb.new(n + '.' + s); b.head = head; b.tail = head + (like.tail - like.head).normalized() * ln; b.align_roll(like.z_axis.copy()); b.parent = parent; b.use_connect = False; b.use_deform = dfm; return b
    new('arm_probe', ua, fo.head, ua, ln=.15); new('arm_bend', ua, ua.head, ua, ln=.15); new('arm_share', ua, ua.head, ua, ln=.15); new('arm_even', ua, ua.head, ua, ln=.15)
    hi = new('arm_hinge', ua, ua.head, ua); fl = new('fore_line', fo, fo.head, hi); new('fore_probe', fo, fo.head, fl, ln=.15)
    ro = new('arm_roll', ua, ua.head, hi, True); ff = new('fore_free', fo, fo.head, fl); new('fore_roll', fo, iw @ side(fit['pivot'], s), ff, True); new('arm_mid', ua, ua.head, ro, True)
    eb['elbow_half.' + s].parent = ro; eb['elbow_ref.' + s].parent = ro; eb['wrist_half.' + s].parent = eb['fore_twist.' + s]
    e, k = rot @ side(fit['e'], s), rot @ side(fit['k'], s) * (1 if s == 'L' else -1)   # k = the arm's line x e, so a turn about the line from e goes to k on both
    info[s] = [e.dot(ua.x_axis), e.dot(ua.z_axis), k.dot(ua.x_axis), k.dot(ua.z_axis), (fo.tail - fo.head).length]
bpy.ops.object.mode_set(mode='OBJECT'); rig.data.use_mirror_x = mirror
S = {k[4:]: float(fit[k]) for k in fit.files if k.startswith('set_')}
for k, v in (('arm_hinge_turn', S['share']), ('roll_up_straight', S['up0']), ('roll_up_bent', S['up1']), ('roll_even', S['even'])):
    rig[k] = v; rig.id_properties_ui(k).update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0)
rig['push_cap'] = float(fit['cap'])   # the crease no further than the new rings
drivers = []
def drive(owner, path, i, expr, **vs):
    d = owner.driver_add(path, i).driver; d.type = 'SCRIPTED'
    for n, src in vs.items():
        v = d.variables.new(); v.name = n; t = v.targets[0]
        if isinstance(src, str): v.type = 'SINGLE_PROP'; t.id = rig; t.data_path = src
        else:
            v.type = 'TRANSFORMS'; t.id = rig; t.bone_target, t.transform_type = src; t.transform_space = 'LOCAL_SPACE'
            if src[1].startswith('ROT'): t.rotation_mode = 'SWING_TWIST_Y'
    assert len(expr) < 256, len(expr); d.expression = expr; drivers.append(d)
P = lambda n: '["%s"]' % n
for s in 'LR':
    pb = lambda n: rig.pose.bones[n + '.' + s]; loc = lambda n, c: 'pose.bones["%s.%s"].location[%d]' % (n, s, c); ex, ez, kx, kz, L = info[s]; sg = 1 if s == 'L' else -1
    c = pb('arm_probe').constraints.new('COPY_LOCATION'); c.target = rig; c.subtarget = 'hand.' + s
    X = {a: ('arm_probe.' + s, 'LOC_' + a.upper()) for a in 'xyz'}
    drive(pb('arm_bend'), 'location', 1, 'degrees(acos(max(-1,min(1,y/sqrt(max(x*x+y*y+z*z,0.0001))))))', **X)
    drive(pb('arm_bend'), 'location', 0, 'atan2(x*%.5f+z*%.5f,x*%.5f+z*%.5f)' % (kx, kz, ex, ez), x=X['x'], z=X['z'])
    f = S['full']   # past full degrees it goes back to nothing at 180
    pb('arm_hinge').rotation_mode = 'XYZ'; drive(pb('arm_hinge'), 'rotation_euler', 1, 'h*smoothstep(%g,%g,b)*(a if abs(a)<%.6f else (1 if a>0 else -1)*(pi-abs(a))*%.6f)' % (S['bend0'], S['bend1'], np.radians(f), f / (180 - f)),
                                                         h=P('arm_hinge_turn'), a=loc('arm_bend', 0), b=loc('arm_bend', 1))
    c = pb('fore_line').constraints.new('DAMPED_TRACK'); c.target = rig; c.subtarget = 'hand.' + s; c.track_axis = 'TRACK_Y'
    c = pb('fore_probe').constraints.new('COPY_ROTATION'); c.target = rig; c.subtarget = 'fore_twist.' + s
    w = '(%d*degrees(w) if %d*degrees(w)<%g else %d*degrees(w)-360)' % (sg, sg, fit['roll_g'], sg); ra, rg = float(fit['roll_a']), float(fit['roll_g'])
    drive(pb('arm_share'), 'location', 0, '%d*radians(min(%s,%g)+(%g)*smoothstep(%g,%g,%s))' % (sg, w, ra, rg - 360 - ra, ra, rg, w), w=('fore_probe.' + s, 'ROT_Y'))
    ef = np.radians(S['even_full'])
    drive(pb('arm_even'), 'location', 0, '-0.5*e*(1-smoothstep(%g,%g,b))*(v if abs(v)<%.6f else (1 if v>0 else -1)*(pi-abs(v))*%.6f)' % (S['up_from'], S['up_to'], ef, ef / (np.pi - ef)), e=P('roll_even'), b=loc('arm_bend', 1), v=('upper_arm.' + s, 'ROT_Y'))
    drive(pb('arm_share'), 'location', 1, 'p+(q-p)*smoothstep(%g,%g,b)' % (S['up_from'], S['up_to']), p=P('roll_up_straight'), q=P('roll_up_bent'), b=loc('arm_bend', 1))
    r, q, ev = loc('arm_share', 0), loc('arm_share', 1), loc('arm_even', 0)
    for n, ex_ in (('arm_roll', 'r*q+n'), ('fore_free', 'r*q+n'), ('fore_roll', '%.5f*(r*(1-q)-n)' % float(fit['ts'][0]))):
        pb(n).rotation_mode = 'XYZ'; drive(pb(n), 'rotation_euler', 1, ex_, r=r, q=q, n=ev)
    t = float(fit['us'][0]); v = '(%d*degrees(v) if %d*degrees(v)<g else %d*degrees(v)-360)' % (sg, sg, sg); pb('arm_mid').rotation_mode = 'XYZ'
    # its own roll, crossing over where the arm's roll jumps as the shoulder's ring does, against arm_roll's
    drive(pb('arm_share'), 'location', 2, '%d*radians(%.5f*(min(%s,a)+(g-360-a)*smoothstep(a,g,%s)))-v' % (sg, .5 + .5 * t, v, v), v=('upper_arm.' + s, 'ROT_Y'), a=P('arm_ring_gap_from'), g=P('arm_ring_gap_to'))
    drive(pb('arm_mid'), 'rotation_euler', 1, 'm-%.5f*(p+r*q+n)' % (1 - t), m=loc('arm_share', 2), p='pose.bones["arm_hinge.%s"].rotation_euler[1]' % s, r=r, q=q, n=ev)
    pb('elbow_half').constraints['Copy Rotation'].subtarget = 'fore_free.' + s

# ---- the weights
deform = {b.name for b in rig.data.bones if b.use_deform}; names = [str(n) for n in fit['names']]
for p, w in zip(fit['P'], fit['W']):
    for s in 'LR':
        i = at(p, s)
        for g in [body.vertex_groups[g.group] for g in me.vertices[i].groups]:
            if g.name in deform: g.remove([i])
        for n, x in zip(names, w):
            if x > 1e-4: n = n if s == 'L' else flip(n); (body.vertex_groups.get(n) or body.vertex_groups.new(name=n)).add([i], float(x), 'REPLACE')
bpy.context.view_layer.update()
print('BUILT: %d drivers, %d not valid, %d not simple' % (len(drivers), sum(not d.is_valid for d in drivers), sum(not d.is_simple_expression for d in drivers)))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
