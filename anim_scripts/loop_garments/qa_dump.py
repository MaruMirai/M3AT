"""Dumps a rig for qa.py (numpy, outside Blender): the Body and Head at rest, the Body's weights, texture places and
shape keys, and each QA pose's skinning matrices, the rig's own driven helper bones (elbow_*, knee_*) included.

  blender -b <rig.blend> --python qa_dump.py -- <out.npz> [poses.npz]

Poses: the rest pose, hard bends of one joint or both sides' (BENDS below), then CLIPS, out of poses.npz (world turns
from rest per bone, taken from the game's clips: anim_scripts/night_weights/select_poses.py). Without poses.npz, the
rest pose alone (the installed rig, for side-by-side pictures). Rig units, Blender's axes: the figure faces -y, its
left (.L) is +x. The clips were made on the installed skeleton, so they come near what a re-export would give."""
import bpy, sys, os
import numpy as np
from mathutils import Matrix, Vector, Quaternion
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

args = sys.argv[sys.argv.index('--') + 1:]
out, poses = args[0], args[1] if len(args) > 1 else None
body = common.Body()
me, rig = body.me, body.rig
W2 = rig.matrix_world
assert W2 == Matrix.Identity(4)
deform = [b.name for b in rig.data.bones if b.use_deform]
W = np.zeros((len(me.vertices), len(deform)))
for i in range(len(me.vertices)):
    for b, w in body.weights(i).items():
        W[i, deform.index(b)] = w
keys = {}
if me.shape_keys:
    M3 = body.M.to_3x3()
    ref = me.shape_keys.reference_key
    for kb in me.shape_keys.key_blocks:
        if kb != ref:
            keys['key_' + kb.name] = np.array([tuple(M3 @ (a.co - b.co)) for a, b in zip(kb.data, ref.data)])
uv = np.array([[tuple(me.uv_layers.active.uv[l].vector) for l in t] for t in body.tri_loops])
head = bpy.data.objects.get('Head')
HV, HT = np.zeros((0, 3)), np.zeros((0, 3), int)
if head:
    head.data.calc_loop_triangles()
    HV = np.array([tuple(head.matrix_world @ v.co) for v in head.data.vertices])
    HT = np.array([tuple(t.vertices) for t in head.data.loop_triangles])

order = sorted(rig.data.bones, key=lambda b: len(b.parent_recursive))
below = {b.name: {b.name} | {c.name for c in b.children_recursive} for b in rig.data.bones}


def towards(bone, way, turns):
    """Turns bone (and all below it) so it points along way."""
    b = rig.data.bones[bone]
    now = turns[bone] @ (b.tail_local - b.head_local).normalized()
    turn(bone, now.rotation_difference(Vector(way).normalized()), turns)


def turn(bone, q, turns):
    for n in below[bone]:
        turns[n] = q @ turns[n]


def about(bone, axis, degrees, turns):
    turn(bone, Quaternion(Vector(axis), np.radians(degrees)), turns)


def both(f):
    def g(t):
        f(t, 'L', 1)
        f(t, 'R', -1)
    return g


def sit(t, s, x):
    about('thigh.' + s, (1, 0, 0), -90, t)
    about('shin.' + s, (1, 0, 0), 90, t)


def kneel(t, s, x):
    about('shin.' + s, (1, 0, 0), 130, t)


def crouch(t, s, x):
    about('thigh.' + s, (1, 0, 0), -110, t)
    about('shin.' + s, (1, 0, 0), 130, t)
    if s == 'L':
        about('spine.001', (1, 0, 0), 30, t)


def stride(t):
    about('thigh.L', (1, 0, 0), -45, t)
    about('thigh.R', (1, 0, 0), 30, t)
    about('shin.R', (1, 0, 0), 40, t)


BENDS = [
    ('rest', lambda t: None),
    ('bend:stride', stride),
    ('bend:sit 90', both(sit)),
    ('bend:kneel, knees 130', both(kneel)),
    ('bend:crouch', both(crouch)),
    ('bend:legs apart', both(lambda t, s, x: about('thigh.' + s, (0, 1, 0), -45 * x, t))),
    ('bend:arms out', both(lambda t, s, x: towards('upper_arm.' + s, (x, 0, 0), t))),
    ('bend:arms up', both(lambda t, s, x: towards('upper_arm.' + s, (0.35 * x, 0, 1), t))),
    ('bend:arms forward', both(lambda t, s, x: towards('upper_arm.' + s, (0.15 * x, -1, 0), t))),
    ('bend:elbows 120', both(lambda t, s, x: about('forearm.' + s, (0, 0, 1), -120 * x, t))),
    ('bend:waist forward 60', lambda t: about('spine.001', (1, 0, 0), 60, t)),
    ('bend:waist back 30', lambda t: about('spine.001', (1, 0, 0), -30, t)),
    ('bend:waist side 35', lambda t: about('spine.001', (0, 1, 0), 35, t)),
    ('bend:waist twist 45', lambda t: about('spine.001', (0, 0, 1), 45, t)),
]
CLIPS = ['walk@', 'run6@', 'sit@', 'work_bench_sit@', 'work_tame_kneel@', 'work_crouch@', 'crawl@', 'work_reach@',
         'work_meditate@', 'cower@', 'pool_climb@', 'melee_slash@', 'lie@', 'hunker@']

names, turns = [], []
if poses:
    for n, f in BENDS:
        t = {b.name: Quaternion() for b in rig.data.bones}
        f(t)
        names.append(n)
        turns.append({b: q.to_matrix() for b, q in t.items()})
    P = np.load(poses)
    gb = [str(b) for b in P['bones']]
    for c in CLIPS:
        k = next(i for i, n in enumerate(P['names']) if str(n).startswith(c))
        names.append(str(P['names'][k]))
        turns.append({b: Matrix(P['R'][k][i].tolist()) for i, b in enumerate(gb)})
else:
    names.append('rest')
    turns.append({})

for pb in rig.pose.bones:
    pb.rotation_mode = 'QUATERNION'
K = []
for t in turns:
    at = {}
    for b in order:
        pk = at[b.parent.name] if b.parent else Matrix.Identity(4)
        driven = b.name.split('.')[0] in ('elbow_half', 'elbow_crease', 'knee_half', 'knee_crease')
        if b.name in t and not driven:
            at[b.name] = Matrix.Translation(pk @ b.head_local) @ t[b.name].to_4x4() @ Matrix.Translation(-b.head_local)
            rig.pose.bones[b.name].matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ at[b.name] @ b.matrix_local
        else:
            at[b.name] = pk   # a helper: its constraint or driver puts it
            rig.pose.bones[b.name].matrix_basis = Matrix.Identity(4)
    for _ in range(3):
        bpy.context.view_layer.update()
    K.append([np.array(rig.pose.bones[n].matrix @ rig.data.bones[n].matrix_local.inverted()) for n in deform])

heads = np.array([tuple(rig.data.bones[n].head_local) for n in deform])
np.savez(out, V=np.array([tuple(c) for c in body.co]), T=np.array(body.tris), UV=uv, W=W, deform=np.array(deform),
         HV=HV, HT=HT, K=np.array(K), names=np.array(names), cell=body.cell, heads=heads, **keys)
print('DUMPED %s: %d body triangles, %d poses, keys %s' % (out, len(body.tris), len(K), [k[4:] for k in keys]))
