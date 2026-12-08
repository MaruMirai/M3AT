# How far a work stroke's tool goes into the body (2026-12-08 night, Maru: "the axe clips into the shoulder at the most
# extreme draw back"). The stroke is posed as the export bakes it (walk.take_at through apply_pose, the rig's helpers and
# drivers too), the tool carried in the right hand as the game carries it (the export's tool line: walk.take_held), and
# points spread over the tool's faces tested against the posed body: inside it (by the nearest face's facing) and how
# deep, and which bone the body there mostly rides.
#   blender -b Models/v2body.blend --python anim_scripts/mocap/tool_clearance.py -- <kind> [--frames N] [--exec '...']
#       [--json out.json]
# Prints one CLEAR line a frame (deepest point, its bone) and the worst.
import bpy, json, math, os, sys
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
kind, frames, out = args[0], None, None
rest = args[1:]
while rest:
    a = rest.pop(0)
    if a == '--frames':
        frames = int(rest.pop(0))
    elif a == '--json':
        out = rest.pop(0)
    elif a == '--exec':
        exec(rest.pop(0), vars(walk))
rig = walk.arm
if rig.animation_data:
    rig.animation_data.action = None
take = walk.TOOL_CLIPS[kind]
frames = frames or take['frames']
model = walk.WORK[kind]['tool']
own = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "M3AT: Maru's 3D Animated Toons", 'Models', model + '.obj')
vs, fs = [], []
with open(own) as f:
    for line in f:
        q = line.split()
        if q and q[0] == 'v':
            x, y, z = map(float, q[1:4])
            vs.append(Vector((-x, z, y)))   # as preview.py reads it
        elif q and q[0] == 'f':
            fs.append([int(i.split('/')[0]) - 1 for i in q[1:]])
# Points over the faces: the corners, and a grid of points across each triangle (of a fan).
pts = list(vs)
for face in fs:
    for i in range(1, len(face) - 1):
        a, b, c = vs[face[0]], vs[face[i]], vs[face[i + 1]]
        n = 6
        for u in range(n + 1):
            for v in range(n + 1 - u):
                pts.append(a + (b - a) * (u / n) + (c - a) * (v / n))
held = walk.take_held(kind)
body = [o for o in walk.body_parts() if o.type == 'MESH']
main = max(body, key=lambda o: len(o.data.vertices))
deforming = {b.name for b in rig.data.bones if b.use_deform}
groups = {g.index: g.name for g in main.vertex_groups if g.name in deforming}
lead = []
for v in main.data.vertices:
    best = max((g for g in v.groups if g.group in groups), key=lambda g: g.weight, default=None)
    lead.append(groups[best.group] if best is not None else '-')
RAYS = [Vector(d).normalized() for d in ((1, 0.13, 0.07), (-0.11, 1, 0.05), (0.09, -0.06, 1), (-1, -0.1, 0.2), (0.1, 0.2, -1))]

def inside(bvh, w):
    """Whether w is inside the body: most of RAYS cross its skin an odd number of times."""
    odd = 0
    for d in RAYS:
        n, o = 0, w.copy()
        for _ in range(40):
            loc, nrm, idx, dist = bvh.ray_cast(o, d)
            if loc is None:
                break
            n += 1
            o = loc + d * 1e-5
        odd += n % 2
    return odd * 2 > len(RAYS)

def seg_dist(p, a, b):
    ab = b - a
    u = min(max((p - a).dot(ab) / ab.length_squared, 0.0), 1.0)
    return (p - (a + ab * u)).length
FIST_SKIP = 0.07   # leg lengths: tool points this near a hand bone are the handle in the fist, not counted

rows, worst = [], (0.0, None)
for f in range(frames):
    t = f / frames
    X, _ = walk.take_at(kind, t)
    walk.HANDS_HELD = walk.hands_held('work_' + kind)
    walk.apply_pose(X)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = main.evaluated_get(dg)
    me = ev.to_mesh()
    V = [main.matrix_world @ p.co for p in me.vertices]
    me.calc_loop_triangles()
    T = [tuple(tr.vertices) for tr in me.loop_triangles]
    ev.to_mesh_clear()
    bvh = BVHTree.FromPolygons(V, T)
    K = (rig.matrix_world @ rig.pose.bones['hand.R'].matrix) @ (rig.matrix_world @ rig.data.bones['hand.R'].matrix_local).inverted()
    M = K @ held
    deep, where, at = 0.0, '-', None
    near, near_bone, near_at = 1e9, '-', None
    hands = [(rig.matrix_world @ rig.pose.bones[h].head, rig.matrix_world @ rig.pose.bones[h].tail) for h in ('hand.R', 'hand.L')]
    for p in pts:
        w = M @ p
        if any(seg_dist(w, a, b) < FIST_SKIP * walk.LEG for a, b in hands):
            continue
        loc, nrm, idx, d = bvh.find_nearest(w)
        if loc is not None and d < near:
            tri = T[idx]
            vi = min(tri, key=lambda i: (V[i] - w).length)
            if lead[vi] not in ('hand.R', 'hand.L') and not lead[vi].startswith(('hand.', 'thumb.', 'forearm.')):
                near, near_bone, near_at = d, lead[vi], w
        if loc is None or d <= deep:
            continue
        if inside(bvh, w):
            tri = T[idx]
            vi = min(tri, key=lambda i: (V[i] - w).length)
            deep, where, at = d, lead[vi], w
    rows.append(dict(f=f, t=t, deep=deep / walk.LEG, bone=where, near=near / walk.LEG, near_bone=near_bone,
                     near_at=list(near_at) if near_at is not None else None))
    print('CLEAR f %3d t %.3f deepest %.4f legs in %s | nearest (not the arms) %.4f legs to %s'
          % (f, t, deep / walk.LEG, where, near / walk.LEG, near_bone))
    if deep > worst[0]:
        worst = (deep, f)
print('CLEAR worst %.4f legs at frame %s of %d' % (worst[0] / walk.LEG, worst[1], frames))
if out:
    with open(out, 'w') as fh:
        json.dump(rows, fh)
