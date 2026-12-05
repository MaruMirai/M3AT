"""Blender: poses a rig file (metarig, Body, Head) through clip frames of a clips.npz (cache_anim.py) and scores, per frame, how
deep each side's forearm and hand sink into the rest of the figure (trunk, legs, head): the sum over those vertices of their
depth inside, by the nearest surface point and its normal (and counted only if rays cast from it say it is inside), in rig units. The upper arm is left out of both sides, as the
trunk is open where the arm joins and the nearest-point test can't tell inside there. For finding a devlog's worst clipping
frames on the old body (devlog_poses.py), not exact: a vertex passing right through a thin part can read as outside.
   blender -b <file.blend> --python scan_clipping.py -- <clips.npz> <out.npz> <part> <parts> [stride] [clip prefixes, comma-separated]"""
import bpy, sys, os, numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index('--') + 1:]
D = np.load(a[0]); CR, gb, cl, fr, cn = D['R'], [str(b) for b in D['bones']], D['clip'], D['frame'], [str(n) for n in D['names']]
part, parts = int(a[2]), int(a[3]); stride = int(a[4]) if len(a) > 4 else 2
pref = tuple(a[5].split(',')) if len(a) > 5 and a[5] else None
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; head = bpy.data.objects['Head']; arm = rig.data
for o in bpy.context.view_layer.objects:
    if o.mode != 'OBJECT':
        bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='OBJECT')
if rig.animation_data: rig.animation_data.action = None
rig.data.pose_position = 'POSE'
for o in bpy.data.objects:
    if o.type == 'MESH' and o not in (body, head):
        for m in o.modifiers: m.show_viewport = False
if body.data.shape_keys:
    for kb in body.data.shape_keys.key_blocks[1:]: kb.value = 0

# Each vertex's part, by its heaviest bone group: 'L'/'R' for the forearm and hand (the moving part scored), 'x' for the
# upper arm and the rig's arm helpers (left out), '' for the rest (the surface they are tested against).
bones = set(arm.bones.keys())
def kind(name):
    side = name[-1] if name[-2:] in ('.L', '.R') else ''
    if name.startswith(('forearm', 'hand', 'thumb', 'fore_', 'wrist_')): return side
    if name.startswith(('upper_arm', 'arm_', 'elbow_')): return 'x'
    return ''
def parts_of(o):
    gn = {g.index: g.name for g in o.vertex_groups if g.name in bones}; out = []
    for v in o.data.vertices:
        w = [(g.weight, gn[g.group]) for g in v.groups if g.group in gn]
        out.append(kind(max(w)[1]) if w else '')
    return out
PB, PH = parts_of(body), parts_of(head)

order = sorted(arm.bones, key=lambda b: len(b.parent_recursive)); names = [b.name for b in order]
src = {n: ('upper_arm' + n[7:] if n.startswith('arm_aim.') else n) for n in names}; live = 'arm_aim.L' in arm.bones
def pose(r):   # as render_pose_compare.py
    for b in order:
        if src[b.name] in gb:
            pb = rig.pose.bones[b.name]; pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = Matrix.Identity(4)
    K = {}
    for b in order:
        pk = K.get(b.parent.name) if b.parent else Matrix.Identity(4); pb = rig.pose.bones[b.name]
        if src[b.name] in gb:
            h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(r[gb.index(src[b.name])].tolist()).to_4x4() @ Matrix.Translation(-h)
            if live and b.name.startswith('upper_arm.'): continue
            pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
        else: K[b.name] = pk
    rig.update_tag(); bpy.context.view_layer.update(); bpy.context.view_layer.update()

RAYS = [Vector(d).normalized() for d in ((0.31, 0.17, 0.93), (-0.83, 0.41, -0.37), (0.12, -0.96, 0.25))]
def inside(tree, p):
    """Whether p is inside by the count of surfaces crossed along three rays (odd: inside), most of the three; the
    trunk is open at the arms and the neck, which one ray may pass through."""
    odd = 0
    for d in RAYS:
        n, q = 0, p
        while n < 40:
            hit = tree.ray_cast(q, d)
            if hit[0] is None: break
            n += 1; q = hit[0] + d * 1e-4
        odd += n % 2
    return odd >= 2
idx = [i for i in range(len(CR)) if fr[i] % stride == 0 and (pref is None or cn[cl[i]].startswith(pref))][part::parts]
S = np.zeros((len(idx), 2), np.float32)
for k, i in enumerate(idx):
    pose(CR[i]); dg = bpy.context.evaluated_depsgraph_get(); V, F, P = [], [], []
    for o, pp in ((body, PB), (head, PH)):
        ev = o.evaluated_get(dg); me = ev.data; base = len(V); mw = ev.matrix_world
        V += [mw @ v.co for v in me.vertices]; P += pp
        F += [[base + j for j in p.vertices] for p in me.polygons if all(pp[j] == '' for j in p.vertices)]
    tree = BVHTree.FromPolygons(V, F)
    for c, sd in enumerate('LR'):
        t = 0.0
        for j, p in enumerate(P):
            if p != sd: continue
            loc, n, _, dist = tree.find_nearest(V[j])
            if loc is not None and (V[j] - loc).dot(n) < 0 and inside(tree, V[j]): t += min(dist, 2.0)
        S[k, c] = t
    if k % 200 == 0: print('at', k, len(idx), flush=True)
np.savez(a[1], idx=np.array(idx), S=S)
print('SCANNED', len(idx))
