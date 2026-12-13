"""Blender: helper bones for the hip in a seated pose (2026-12-11, Maru: "try helper bones to help the hip thigh joints
in a seated position"). Never saves over its input.
  blender -b Models/v2body.blend --python anim_scripts/hip_helpers/build_hip_helpers.py -- <out.blend> [settings JSON]

Per side (X = L, R), all with their rest axes along the world's (the bone points +y, roll 0), so a channel's x, y, z
are the world's at rest:
- hip_probe.X (no deform): child of spine at the knee, Copy Location from the shin's head, so its local place is how
  far the knee has moved in the pelvis's frame.
- hip_vals.X (no deform): loc x = the thigh's forward swing in degrees, from the probe: the knee's angle in the side
  view (forward against down), less the rest angle. Knees apart, a twist or the leg back don't count (back is negative,
  and every helper uses max(b, 0)).
- seat.X: child of hip_half.X at the hip joint, so with nothing driven it is hip_half. Turned back by seat_turn of
  the swing (hip_half turns half of it, so the lower cheek follows (0.5 - seat_turn) of the thigh), then slid by
  seat_push (cells of body at 90 degrees, back and down as seen at 90; it grows as 1 - cos b) so the cheek sits on the
  seat instead of folding forward under the thigh.
- hip_crease.X: child of hip_half.X at the hip joint, slid along hip_half's front (the bend's inside; at a swing b
  hip_half has turned b/2, so this is the fold's bisector) by hip_push_gain * hip_push_k * min(1/cos(b/2) - 1,
  hip_push_cap): the knee crease's rule, so the groin fold doesn't sink into the belly.
Weights: the lower cheek's share of hip_half and thigh moves to seat.X by SEAT (vertex: fraction; numbers on the
left, the right found by mirror, the middle line split between the sides), the groin fold's to hip_crease.X by
CREASE. Spine and other bones keep their weight, so nothing moves at rest.
Rig properties (live, to pose with): seat_turn, seat_push, seat_push_back, seat_push_down, hip_push_gain, hip_push_k,
hip_push_cap."""
import bpy, sys, json, math
from mathutils import Vector, Matrix, kdtree

argv = sys.argv[sys.argv.index('--') + 1:]
out = argv[0]
S = dict(seat_turn=0.3, seat_push=1.0, seat_push_back=0.2, seat_push_down=0.15, hip_push_gain=1.0, hip_push_k=0.9,
         hip_push_cap=0.6, crease_spine=0.8,
         # vertex (left side or middle) -> share of its hip_half + thigh weight given to seat.L
         SEAT={'292': 1.0, '293': 1.0, '210': 1.0, '558': 0.9, '209': 0.8, '291': 0.6, '557': 0.6, '15': 1.0, '430': 1.0,
               '568': 0.8, '177': 0.5, '176': 0.4, '1': 0.3, '208': 0.2, '290': 0.3},
         CREASE={'287': 1.0, '288': 0.8, '286': 0.8, '14': 1.0, '205': 0.4, '206': 0.4, '429': 0.4})
if len(argv) > 1: S.update(json.load(open(argv[1])))
assert bpy.path.abspath(out) != bpy.data.filepath, 'never over the file it opened'

rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; me = body.data
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
for k in ('seat_turn', 'seat_push', 'seat_push_back', 'seat_push_down', 'hip_push_gain', 'hip_push_k', 'hip_push_cap'):
    rig[k] = float(S[k])

# --- bones
bpy.context.view_layer.objects.active = rig; rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT'); eb = rig.data.edit_bones
for s in 'LR':
    hip = eb['thigh.' + s].head.copy(); knee = eb['shin.' + s].head.copy()
    def add(name, at, parent, deform):
        b = eb.new(name); b.head = at; b.tail = at + Vector((0, 0.5, 0)); b.roll = 0
        b.parent = eb[parent]; b.use_connect = False; b.use_deform = deform; return b
    add('hip_probe.' + s, knee, 'spine', False)
    add('hip_vals.' + s, hip + Vector((0, 0, -0.2)), 'spine', False)
    add('seat.' + s, hip, 'hip_half.' + s, True)
    add('hip_crease.' + s, hip, 'hip_half.' + s, True)
bpy.ops.object.mode_set(mode='POSE')
for bn in [b.name for b in rig.data.bones if b.name.split('.')[0] in ('hip_probe', 'hip_vals', 'seat', 'hip_crease')]:
    rig.pose.bones[bn].rotation_mode = 'XYZ'
    for col in rig.data.collections_all:   # show them with the other helpers, if the rig keeps them in a collection
        if 'knee_crease.L' in [b.name for b in col.bones] and bn not in [b.name for b in col.bones]: col.assign(rig.data.bones[bn])

def var(d, name, kind, bone=None, prop=None, channel=None, space='LOCAL_SPACE'):
    v = d.driver.variables.new(); v.name = name
    if kind == 'prop':
        v.type = 'SINGLE_PROP'; v.targets[0].id = rig; v.targets[0].data_path = '["%s"]' % prop
    elif kind == 'chan':
        v.type = 'SINGLE_PROP'; v.targets[0].id = rig; v.targets[0].data_path = 'pose.bones["%s"].location[%d]' % (bone, channel)
    else:
        v.type = 'TRANSFORMS'; t = v.targets[0]; t.id = rig; t.bone_target = bone; t.transform_type = kind; t.transform_space = space
def drive(bone, path, idx, expr, vars_):
    d = rig.pose.bones[bone].driver_add(path, idx); d.driver.type = 'SCRIPTED'
    for v in vars_: var(d, *v[:2], **v[2])
    d.driver.expression = expr
    for m in list(d.modifiers): d.modifiers.remove(m)
    return d

for s in 'LR':
    pb = rig.pose.bones['hip_probe.' + s]; c = pb.constraints.new('COPY_LOCATION'); c.target = rig; c.subtarget = 'shin.' + s
    K = rig.data.bones['shin.' + s].head_local - rig.data.bones['thigh.' + s].head_local
    b0 = math.degrees(math.atan2(-K.y, -K.z))
    # the swing: the knee's direction from the hip in the side view, forward (-y) against down (-z), less the rest's
    drive('hip_vals.' + s, 'location', 0, 'degrees(atan2(%.5f-y,%.5f-z))-%.5f' % (-K.y, -K.z, b0),
          [('y', 'LOC_Y', dict(bone='hip_probe.' + s)), ('z', 'LOC_Z', dict(bone='hip_probe.' + s))])
    B = [('b', 'chan', dict(bone='hip_vals.' + s, channel=0))]
    drive('seat.' + s, 'rotation_euler', 0, 'radians(t*max(b,0))', B + [('t', 'prop', dict(prop='seat_turn'))])
    # the push as seen at 90 (world back +y, down -z) put in hip_half's frame there (turned -45 about x), grown as 1 - cos b
    for i, ax in ((1, 'y'), (2, 'z')):
        a = math.radians(45)
        expr = 'p*(%s)*(1-cos(radians(min(max(b,0),150))))' % (
            'k*%.5f+d*%.5f' % (math.cos(a), math.sin(a)) if ax == 'y' else 'k*%.5f-d*%.5f' % (math.sin(a), math.cos(a)))
        drive('seat.' + s, 'location', i, expr, B + [('p', 'prop', dict(prop='seat_push')), ('k', 'prop', dict(prop='seat_push_back')),
                                                     ('d', 'prop', dict(prop='seat_push_down'))])
    drive('hip_crease.' + s, 'location', 1, '-g*k*min(1/cos(radians(max(b,0))/2)-1,c)',
          B + [('g', 'prop', dict(prop='hip_push_gain')), ('k', 'prop', dict(prop='hip_push_k')), ('c', 'prop', dict(prop='hip_push_cap'))])
bpy.ops.object.mode_set(mode='OBJECT')

# --- weights
V = [v.co.copy() for v in me.vertices]
kd = kdtree.KDTree(len(V))
for i, p in enumerate(V): kd.insert(p, i)
kd.balance()
def twin(i):
    co, k, dist = kd.find(Vector((-V[i].x, V[i].y, V[i].z))); assert dist < 1e-4, (i, dist); return k
G = {g.name: g for g in body.vertex_groups}
for s in 'LR':
    for n in ('seat.', 'hip_crease.'):
        if n + s not in G: G[n + s] = body.vertex_groups.new(name=n + s)
def wt(i, name):
    g = G.get(name)
    if g is None: return 0.0
    for e in me.vertices[i].groups:
        if e.group == g.index: return e.weight
    return 0.0
def move(i, share, side, to, spine=0.0):
    """share of vertex i's hip_half.side and thigh.side weight to `to`.side, and `spine` of its spine weight (half of
    that on the middle line, where both sides take from it)."""
    got = 0.0
    for n in ('hip_half.', 'thigh.'):
        w = wt(i, n + side)
        if w <= 0: continue
        G[n + side].add([i], w * (1 - share), 'REPLACE'); got += w * share
    if spine > 0:
        w = wt(i, 'spine'); f = spine * (0.5 if abs(V[i].x) < 1e-4 else 1.0)
        if w > 0: G['spine'].add([i], w - w0[i] * f, 'REPLACE'); got += w0[i] * f
    if got > 0: G[to + side].add([i], wt(i, to + side) + got, 'REPLACE')
w0 = [wt(i, 'spine') for i in range(len(V))]   # the spine weight before any is moved
for table, to, sp in ((S['SEAT'], 'seat.', 0.0), (S['CREASE'], 'hip_crease.', S['crease_spine'])):
    for k, share in table.items():
        i = int(k)
        if abs(V[i].x) < 1e-4:   # the middle line: each side's own weights go to that side's bone
            move(i, share, 'L', to, sp * share); move(i, share, 'R', to, sp * share)
        else:
            assert V[i].x > 0, 'left-side numbers only (%d)' % i
            move(i, share, 'L', to, sp * share); move(twin(i), share, 'R', to, sp * share)
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
print('SAVED', out)
