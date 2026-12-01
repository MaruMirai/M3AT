"""Blender: checks a build_knee_fan.py body. Loose and non-manifold edges, weight sums, then both shins turned by
0..160 about the fit's hinge and each knee vertex's posed place compared with the lab's (knee_fan.py's pose: the crease
pair on the half turn plus the push, the rings' fronts on the half turn, the shin's own vertices the full turn).
  blender -b <built.blend> --python anim_scripts/joint_lab/b_knee_check.py -- <knee_fan.npz>"""
import bpy, bmesh, math, sys, numpy as np
from mathutils import Matrix, Vector
f = np.load(sys.argv[sys.argv.index('--') + 1])
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; me = body.data
bm = bmesh.new(); bm.from_mesh(me)
print('LOOSE edges %d, verts %d; NON-MANIFOLD %d; boundary %d' % (
    sum(not e.link_faces for e in bm.edges), sum(not v.link_faces for v in bm.verts),
    sum(len(e.link_faces) > 2 for e in bm.edges), sum(len(e.link_faces) == 1 for e in bm.edges)))
bm.free()
deform = {b.name for b in rig.data.bones if b.use_deform}
gn = {g.index: g.name for g in body.vertex_groups}
sums = [sum(g.weight for g in v.groups if gn[g.group] in deform) for v in me.vertices]
print('WEIGHT SUM min %.3f max %.3f' % (min(sums), max(sums)))
V = np.array([tuple(body.matrix_world @ v.co) for v in me.vertices])
M = V * [-1, 1, 1]
print('MIRROR worst %.6f' % max(np.linalg.norm(V - M[i], axis=1).min() for i in range(len(V))))
def find(p): k = int(np.argmin(np.linalg.norm(V - p, axis=1))); assert np.linalg.norm(V[k] - p) < 1e-4; return k
FV = f['V']; J = f['J']; ax = f['axis']; inner = f['inner']; r = float(f['r']); cap = float(f['cap'])
AC = [int(i) for i in f['AC']]; HALF = [int(i) for i in f['AM']] + [int(i) for i in f['BM']]
SHIN = [int(i) for i in range(384, 393)] if len(f['x']) > 3 and float(f['x'][3]) >= 0.999 else []
def rot(a, deg):
    a = np.asarray(a) / np.linalg.norm(a); t = math.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]]); return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K
rig.data.pose_position = 'POSE'
if rig.animation_data: rig.animation_data.action = None
for deg in (0, 45, 90, 120, 145, 160):
    for pb in rig.pose.bones: pb.matrix_basis = Matrix()
    bpy.context.view_layer.update()
    for s in 'LR':
        a = Vector(ax) if s == 'L' else Vector((ax[0], -ax[1], -ax[2])); pb = rig.pose.bones['shin.' + s]; h = pb.head.copy()
        pb.matrix = Matrix.Translation(h) @ Matrix.Rotation(math.radians(deg), 4, a) @ Matrix.Translation(-h) @ pb.matrix
    bpy.context.view_layer.update()
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get()); m2 = ev.to_mesh()
    P = np.array([tuple(body.matrix_world @ v.co) for v in m2.vertices]); ev.to_mesh_clear()
    push = min(r * (1 / math.cos(math.radians(deg) / 2) - 1), cap * r)
    worst = 0.0
    for side, sg in (('L', 1), ('R', -1)):
        fl = np.array([sg, 1, 1]); Js = J * fl; axs = ax if sg > 0 else ax * [1, -1, -1]; ins = inner * fl
        Rh = rot(axs, deg / 2); Rf = rot(axs, deg)
        for ids, kind in ((AC, 'c'), (HALF, 'h'), (SHIN, 'f')):
            for i in ids:
                p0 = FV[i] * fl; k = find(p0)
                want = (Rf if kind == 'f' else Rh) @ (p0 - Js) + Js + (push * (Rh @ ins) if kind == 'c' else 0)
                worst = max(worst, float(np.linalg.norm(P[k] - want)))
    print('POSE %3d push L %.4f R %.4f (lab %.4f); worst vertex off the lab %.5f' % (
        deg, rig.pose.bones['knee_crease.L'].location.z, rig.pose.bones['knee_crease.R'].location.z, push, worst))
print('DRIVERS valid', [d.driver.is_valid for d in rig.animation_data.drivers])
