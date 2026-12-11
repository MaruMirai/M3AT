"""blender -b Models/v2body.blend --python anim_scripts/head_remesh/nose_pull.py -- <out folder> name [name ...] [--check]
Pulls each mask's points over the nose forward (-y, the face's way) with a smooth proportional falloff about the nose
tip, by the least amount that leaves every head sample in NOSE_BOX at least CLEAR behind the mask (the face layers'
lift). Keys untouched (the export fits a hard garment's keys)."""
import sys, os
import bpy, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from glb_edit import Prim, read_glb, to_blender, to_gltf, world_matrix, write

argv = sys.argv[sys.argv.index('--') + 1:]
check = '--check' in argv
argv = [a for a in argv if a != '--check']
out, names = argv[0], argv[1:]
GARMENTS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'Models', 'garments')
CLEAR = 0.09          # units: FACE_LIFT (0.047) + the layers' 1.003-1.004 growth (~0.02) + a little
RADIUS = 1.6          # units: the pull fades to nothing this far from the nose tip
TIP = np.array([0.0, -4.13, 22.12])
NOSE_BOX = dict(x=1.2, zlo=21.3, zhi=23.0, y=-3.0)   # head samples counted as the nose (front of y, within x, z)

head = bpy.data.objects['Head']
for m in head.modifiers:
    m.show_viewport = False
if head.data.shape_keys:
    for k in head.data.shape_keys.key_blocks[1:]:
        k.value = 0.0
dg = bpy.context.evaluated_depsgraph_get()
ev = head.evaluated_get(dg); me = ev.to_mesh()
V = np.array([tuple(head.matrix_world @ v.co) for v in me.vertices])
me.calc_loop_triangles(); T = np.array([tuple(t.vertices) for t in me.loop_triangles]); ev.to_mesh_clear()
bary = [(a / 8, b / 8, 1 - a / 8 - b / 8) for a in range(9) for b in range(9 - a)]
S, N = [], []
for t in T:
    A, B, C = V[t]
    n = np.cross(B - A, C - A); n /= max(np.linalg.norm(n), 1e-12)
    for u, v, w in bary:
        S.append(u * A + v * B + w * C); N.append(n)
S, N = np.array(S), np.array(N)
m = (np.abs(S[:, 0]) < NOSE_BOX['x']) & (S[:, 2] > NOSE_BOX['zlo']) & (S[:, 2] < NOSE_BOX['zhi']) & (S[:, 1] < NOSE_BOX['y'])
S, N = S[m], N[m]


def shortfall(P, tris):
    """The most any nose sample lacks of CLEAR in front of it to the garment, among samples the garment covers
    (it meets the garment looking out or in within 1 unit)."""
    bvh = BVHTree.FromPolygons([Vector(p) for p in P], tris, all_triangles=True)
    worst = 0.0
    for s, n in zip(S, N):
        hin = bvh.ray_cast(Vector(s + n * 1e-4), Vector(-n), 1.0)
        if hin[0] is not None:
            worst = max(worst, hin[3] + CLEAR); continue
        hout = bvh.ray_cast(Vector(s - n * 1e-4), Vector(n), CLEAR)
        if hout[0] is not None:
            worst = max(worst, CLEAR - hout[3])
    return worst


def falloff(P):
    t = np.clip(np.linalg.norm(P - TIP, axis=1) / RADIUS, 0, 1)
    return 1 - (3 * t * t - 2 * t ** 3)   # smooth, 1 at the tip


os.makedirs(out, exist_ok=True)
for name in names:
    j, binary = read_glb(os.path.join(GARMENTS, name + '.glb'))
    assert len(j['meshes']) == 1 and len(j['meshes'][0]['primitives']) == 1, name
    pr = Prim(j, binary, 0, j['meshes'][0]['primitives'][0])
    M = world_matrix(j, 0); m3 = np.linalg.inv(M[:3, :3])
    P0 = to_blender(pr.attrs['POSITION'] @ M[:3, :3].T + M[:3, 3])
    tris = pr.tri.tolist()
    f = falloff(P0)
    before = shortfall(P0, tris)
    lo, hi = 0.0, 1.5
    if shortfall(P0, tris) <= 1e-4:
        hi = 0.0
    else:
        for _ in range(18):
            d = (lo + hi) / 2
            if shortfall(P0 + np.outer(f * d, [0, -1, 0]), tris) > 1e-4:
                lo = d
            else:
                hi = d
    d = hi
    moved = (f * d > 1e-4).sum()
    print('NOSE %-12s short %.3f -> %.3f with a pull of %.3f units (%.4f cells), %d of %d points moved'
          % (name, before, shortfall(P0 + np.outer(f * d, [0, -1, 0]), tris), d, d * 0.0424, moved, len(P0)))
    if check or d == 0:
        continue
    move = np.outer(f * d, [0, -1, 0])
    for g in range(len(P0)):
        if f[g] > 0:
            pr.attrs['POSITION'][g] = pr.attrs['POSITION'][g] + m3 @ to_gltf(move[g])
    write(j, binary, pr, os.path.join(out, name + '.glb'))
