"""blender -b <rig.blend> --python anim_scripts/head_remesh/mask_clip.py -- <garments folder> [key=value ...]
For each face garment: how far the Head's surface comes through it (rig units), at rest.
Samples the head's triangles densely; from each sample looks inward along the face normal: a garment met within
DEEP means the head stands outside the garment there (pokes through) by that much. Also counts samples where the
garment is nearer outside than LIFT (the face art, lifted FACE_LIFT, would show through)."""
import sys, os
import bpy, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from glb_edit import Prim, read_glb, to_blender, world_matrix

argv = sys.argv[sys.argv.index('--') + 1:]
folder = argv[0]
keyvals = dict(a.split('=') for a in argv[1:])
NAMES = ['warVeil', 'blindfold', 'visageMask', 'warMask', 'gasMask', 'clothMask', 'cultistMask',
         'ceremonialCultistMask', 'glasses', 'sunglasses', 'goggles', 'hatHood', 'broadwrap', 'headwrap']
DEEP = 1.0
LIFT = 0.07   # the face layers' stand-off: FACE_LIFT plus their 1.003-1.004 growth

head = bpy.data.objects['Head']
if head.data.shape_keys:
    print('head keys:', [(k.name, round(k.value, 3)) for k in head.data.shape_keys.key_blocks])
    for k in head.data.shape_keys.key_blocks:
        k.value = float(keyvals.get(k.name, 0.0)) if k.name != 'Basis' else k.value
dg = bpy.context.evaluated_depsgraph_get()
# head without the armature's pose: take shape keys only
for m in head.modifiers:
    m.show_viewport = False
dg.update()
ev = head.evaluated_get(dg)
me = ev.to_mesh()
mw = head.matrix_world
V = np.array([tuple(mw @ v.co) for v in me.vertices])
me.calc_loop_triangles()
T = np.array([tuple(t.vertices) for t in me.loop_triangles])
ev.to_mesh_clear()
# samples on each triangle
bary = [(a / 6, b / 6, 1 - a / 6 - b / 6) for a in range(7) for b in range(7 - a)]
S, N = [], []
for t in T:
    A, B, C = V[t]
    n = np.cross(B - A, C - A); n /= max(np.linalg.norm(n), 1e-12)
    for u, v, w in bary:
        S.append(u * A + v * B + w * C); N.append(n)
S, N = np.array(S), np.array(N)
print('head: %d verts, %d samples, z %.2f..%.2f, front y min %.2f' % (len(V), len(S), V[:, 2].min(), V[:, 2].max(), V[:, 1].min()))

for name in NAMES:
    path = os.path.join(folder, name + '.glb')
    if not os.path.exists(path):
        print('%-24s missing' % name); continue
    j, binary = read_glb(path)
    verts, tris = [], []
    for mi, mesh in enumerate(j['meshes']):
        for prim in mesh['primitives']:
            if 'POSITION' not in prim['attributes']:
                continue
            pr = Prim(j, binary, mi, prim)
            M = world_matrix(j, mi)
            P = to_blender(pr.attrs['POSITION'] @ M[:3, :3].T + M[:3, 3])
            tris += (pr.tri + len(verts)).tolist()
            verts += P.tolist()
    bvh = BVHTree.FromPolygons([Vector(p) for p in verts], tris, all_triangles=True)
    poke, lift = [], []
    for s, n in zip(S, N):
        # only samples the garment covers: something within DEEP outward or inward
        hit_in = bvh.ray_cast(Vector(s + n * 1e-4), Vector(-n), DEEP)
        if hit_in[0] is not None:
            poke.append((hit_in[3], s))
            continue
        hit_out = bvh.ray_cast(Vector(s - n * 1e-4), Vector(n), LIFT)
        if hit_out[0] is not None:
            lift.append((hit_out[3], s))
    if poke:
        d = np.array([p[0] for p in poke]); pts = np.array([p[1] for p in poke])
        deep = pts[d > 0.02]
        where = ''
        if len(deep):
            where = ' deepest at (%.2f, %.2f, %.2f); >0.02 at z %.2f..%.2f, y %.2f..%.2f' % (
                *pts[d.argmax()], deep[:, 2].min(), deep[:, 2].max(), deep[:, 1].min(), deep[:, 1].max())
        print('%-24s THROUGH %4d samples (%4d over 0.02), most %.3f units (%.4f cells)%s; within lift %d'
              % (name, len(poke), (d > 0.02).sum(), d.max(), d.max() * 0.0424, where, len(lift)))
    else:
        print('%-24s clear; within lift %d' % (name, len(lift)))
    front = [(d, s) for d, s in poke + [(-d, s) for d, s in lift] if s[1] < -2.0]
    if front:
        P = np.array([s for _, s in front]); D = np.array([d for d, _ in front])
        # group by height bands on the face
        for lo, hi, what in ((23.6, 30, 'eyes/brow'), (22.6, 23.6, 'under eyes/cheeks'), (21.6, 22.6, 'nose'), (19, 21.6, 'mouth/chin')):
            m = (P[:, 2] >= lo) & (P[:, 2] < hi)
            if m.any():
                print('      front %-18s %3d samples where the face art would show (through by up to %.3f units)' % (what, m.sum(), D[m].max() + LIFT))
