# How much a pose squashes, stretches and shears the skin round a joint (2026-12-08 night, for the punch's shoulder): the
# body posed as the game plays a clip (walk.apply_pose, the rig's helpers and drivers too), each triangle within a radius
# of a bone's head (in the rest pose) compared with itself at rest: its area ratio, and its shear (the larger stretch over
# the smaller of the triangle's own 2D deformation, 1 for none). Also any triangle turned over against its neighbours'
# average facing (a fold).
#   blender -b Models/v2body.blend --python anim_scripts/mocap/skin_strain.py -- <clip> <t,t,...> [--bone B] [--radius R]
#       [--exec 'statements in walk'] [--label L]
# Prints one STRAIN line a pose.
import bpy, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
clip, ats = args[0], [float(v) for v in args[1].split(',')]
bone, radius, label = 'upper_arm.R', 0.16, ''
rest = args[2:]
while rest:
    a = rest.pop(0)
    if a == '--bone':
        bone = rest.pop(0)
    elif a == '--radius':
        radius = float(rest.pop(0))
    elif a == '--label':
        label = rest.pop(0)
    elif a == '--exec':
        exec(rest.pop(0), vars(walk))
rig = walk.arm
if rig.animation_data:
    rig.animation_data.action = None
body = [o for o in walk.body_parts() if o.type == 'MESH']
main = max(body, key=lambda o: len(o.data.vertices))

def mesh_now():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = main.evaluated_get(dg)
    m = ev.to_mesh()
    v = np.array([main.matrix_world @ p.co for p in m.vertices])
    ev.to_mesh_clear()
    return v

me = main.data
me.calc_loop_triangles()
tris = np.array([t.vertices[:] for t in me.loop_triangles])
walk.apply_pose({})
bpy.context.view_layer.update()
V0 = mesh_now()
centre = np.array(rig.matrix_world @ rig.data.bones[bone].head_local)
mid0 = V0[tris].mean(axis=1)
near = np.linalg.norm(mid0 - centre, axis=1) < radius * walk.LEG
T = tris[near]

def frame2d(P):
    e1 = P[:, 1] - P[:, 0]
    e2 = P[:, 2] - P[:, 0]
    n = np.cross(e1, e2)
    area = np.linalg.norm(n, axis=1) * 0.5
    u = e1 / np.linalg.norm(e1, axis=1)[:, None]
    w = np.cross(n / np.linalg.norm(n, axis=1)[:, None], u)
    M = np.stack([np.stack([(e1 * u).sum(1), (e1 * w).sum(1)], 1), np.stack([(e2 * u).sum(1), (e2 * w).sum(1)], 1)], 2)
    return M, area, n / (2 * area[:, None])

M0, A0, N0 = frame2d(V0[T])
for t in ats:
    X = walk.strike_at(t, clip)[0] if not clip.startswith('work:') else walk.WORK_POSE(clip[5:], t)
    walk.HANDS_HELD = walk.hands_held(clip)
    walk.apply_pose(X)
    bpy.context.view_layer.update()
    V = mesh_now()
    M, A, N = frame2d(V[T])
    F = M @ np.linalg.inv(M0)
    s = np.linalg.svd(F, compute_uv=False)
    shear = s[:, 0] / np.maximum(s[:, 1], 1e-9)
    ratio = A / A0
    # turned over: facing against the area-weighted average facing of the triangles sharing its corners
    avg = np.zeros((len(V), 3))
    for k in range(3):
        np.add.at(avg, T[:, k], N * A[:, None])
    nb = avg[T].sum(axis=1)
    flipped = int(((N * nb).sum(1) < 0).sum())
    print('STRAIN %s %s t=%.2f tris %d | area min %.2f p5 %.2f max %.2f | shear p95 %.2f max %.2f | squashed<0.5: %d | folds %d'
          % (label, clip, t, len(T), ratio.min(), np.percentile(ratio, 5), ratio.max(), np.percentile(shear, 95), shear.max(),
             int((ratio < 0.5).sum()), flipped))
