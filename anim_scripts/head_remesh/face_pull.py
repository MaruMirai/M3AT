"""blender -b Models/v2body.blend --python anim_scripts/head_remesh/face_pull.py -- <out folder> name [name ...] [--check]
                                    [--radius r] [--clear c]

Pulls a face garment out wherever the head (and the face layers on it) would show through it, keeping its shape: each
head sample on the face (FACE box) that the garment covers but stands less than CLEAR in front of pulls the garment's
points near where its normal meets the garment out along that normal by the shortfall, faded smoothly to nothing at
RADIUS (a proportional pull, as Blender's). Rounds until nothing is short. Keys untouched (the export fits a hard
garment's). nose_pull.py beside it did the nose alone (2026-12-11); this does the whole face, made for the Blindfold's
top edge over the brows, where Facial Animation's skin-coloured lid covers showed through as ragged teeth (2026-12-13).
The head at its rest (Basis), as the game draws the chibi."""
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from glb_edit import Prim, read_glb, to_blender, to_gltf, world_matrix, write

argv = sys.argv[sys.argv.index('--') + 1:]
check = '--check' in argv
argv = [a for a in argv if a != '--check']
whole = '--whole' in argv   # the whole head, not the face alone: SKIN_CLEAR off the face (the Blindfold's strap, 2026-12-13)
argv = [a for a in argv if a != '--whole']


def option(name, default):
    if name in argv:
        i = argv.index(name)
        v = float(argv[i + 1])
        del argv[i:i + 2]
        return v
    return default


RADIUS = option('--radius', 0.6)   # rig units: a pull fades to nothing this far from where it pulls
CLEAR = option('--clear', 0.09)    # rig units: FACE_LIFT (0.047) + the layers' 1.003-1.004 growth (~0.02) + a little
SKIN_CLEAR = option('--skin-clear', 0.03)   # rig units, off the face with --whole: bare skin, so only enough not to flicker
out, names = argv[0], argv[1:]
GARMENTS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'Models', 'garments')
FACE = dict(y=-1.5, zlo=20.6, zhi=26.0)   # the face patch's reach on the head (front of y, between the heights)
LOOK = 1.0         # rig units: how far in from a head sample the garment is looked for (a strap sunk deeper than half
                   # a unit at the back of the head, the Blindfold's, was missed at 0.5); the ears are left out instead
EARS = dict(x=4.0, ylo=-1.6, yhi=1.6, zlo=21.4, zhi=25.0)   # with --whole: the ears (thin, so a look in passes through
                   # them to the hat beyond, and a hat pulled out round one would balloon), left out
ROUNDS = 20

head = bpy.data.objects['Head']
for m in head.modifiers:
    m.show_viewport = False
if head.data.shape_keys:
    for k in head.data.shape_keys.key_blocks[1:]:
        k.value = 0.0
ev = head.evaluated_get(bpy.context.evaluated_depsgraph_get())
me = ev.to_mesh()
V = np.array([tuple(head.matrix_world @ v.co) for v in me.vertices])
me.calc_loop_triangles()
T = np.array([tuple(t.vertices) for t in me.loop_triangles])
ev.to_mesh_clear()
bary = [(a / 8, b / 8, 1 - a / 8 - b / 8) for a in range(9) for b in range(9 - a)]
S, N = [], []
for t in T:
    A, B, C = V[t]
    n = np.cross(B - A, C - A)
    n /= max(np.linalg.norm(n), 1e-12)
    for u, v, w in bary:
        S.append(u * A + v * B + w * C)
        N.append(n)
S, N = np.array(S), np.array(N)
face = (S[:, 1] < FACE['y']) & (S[:, 2] > FACE['zlo']) & (S[:, 2] < FACE['zhi'])
if whole:
    ear = (np.abs(S[:, 0]) > EARS['x']) & (S[:, 1] > EARS['ylo']) & (S[:, 1] < EARS['yhi']) & \
          (S[:, 2] > EARS['zlo']) & (S[:, 2] < EARS['zhi'])
    S, N, face = S[~ear], N[~ear], face[~ear]
    WANT = np.where(face, CLEAR, SKIN_CLEAR)
else:
    S, N = S[face], N[face]
    WANT = np.full(len(S), CLEAR)


def shortfalls(P, tris):
    """(sample index, shortfall, where its normal meets the garment) for each face sample the garment stands less than
    CLEAR in front of (or behind: the head through it)."""
    bvh = BVHTree.FromPolygons([Vector(p) for p in P], tris, all_triangles=True)
    found = []
    for i, (s, n) in enumerate(zip(S, N)):
        want = WANT[i]
        hin = bvh.ray_cast(Vector(s + n * 1e-4), Vector(-n), LOOK)
        if hin[0] is not None:
            found.append((i, hin[3] + want, np.array(hin[0])))
            continue
        hout = bvh.ray_cast(Vector(s - n * 1e-4), Vector(n), want)
        if hout[0] is not None:
            found.append((i, want - hout[3], np.array(hout[0])))
    return found


def smooth(t):
    t = np.clip(t, 0, 1)
    return 1 - (3 * t * t - 2 * t ** 3)


os.makedirs(out, exist_ok=True)
for name in names:
    path = os.path.join(GARMENTS, name + '.glb')
    if not os.path.exists(path):
        print('FACE %-14s no file' % name)
        continue
    j, binary = read_glb(path)
    prims = []
    for mi, mesh in enumerate(j['meshes']):
        for pi, prim in enumerate(mesh['primitives']):
            if 'POSITION' in prim['attributes']:
                prims.append((mi, pi, Prim(j, binary, mi, prim)))
    parts, tris, start = [], [], 0
    for mi, pi, pr in prims:
        M = world_matrix(j, mi)
        parts.append(to_blender(pr.attrs['POSITION'] @ M[:3, :3].T + M[:3, 3]))
        tris += (pr.tri + start).tolist()
        start += len(parts[-1])
    P0 = np.vstack(parts)
    P = P0.copy()
    first = shortfalls(P, tris)
    worst0 = max((f[1] for f in first), default=0.0)
    for r in range(ROUNDS):
        found = shortfalls(P, tris)
        if not found or max(f[1] for f in found) < 1e-3:
            break
        # each vertex takes, per pull, the shortfall times the falloff from where it pulls, along that sample's
        # normal; of all pulls on a vertex the largest (so overlapping pulls don't add up), a little over to settle
        best = np.zeros(len(P))
        move = np.zeros_like(P)
        for i, short, at in found:
            f = smooth(np.linalg.norm(P - at, axis=1) / RADIUS) * short * 1.05
            better = f > best
            best[better] = f[better]
            move[better] = np.outer(f[better], N[i])
        P = P + move
    left = shortfalls(P, tris)
    moved = np.linalg.norm(P - P0, axis=1)
    print('FACE %-14s short %.3f (%d samples) -> %.3f (%d), %d of %d points moved, most %.3f units (%.4f cells)'
          % (name, worst0, len(first), max((f[1] for f in left), default=0.0), len(left), (moved > 1e-4).sum(), len(P),
             moved.max(), moved.max() * 0.0424))
    if first:
        Z = S[[f[0] for f in first]]
        print('     short at z %.2f..%.2f, x %.2f..%.2f, y %.2f..%.2f (back %d, face %d)' % (Z[:, 2].min(), Z[:, 2].max(), Z[:, 0].min(), Z[:, 0].max(), Z[:, 1].min(), Z[:, 1].max(), (Z[:, 1] > 0.5).sum(), (WANT[[f[0] for f in first]] > SKIN_CLEAR).sum()))
    if check or not (moved > 1e-4).any():
        continue
    start = 0
    for k, (mi, pi, pr) in enumerate(prims):
        M = world_matrix(j, mi)
        m3 = np.linalg.inv(M[:3, :3])
        n = len(pr.attrs['POSITION'])
        for g in range(n):
            if moved[start + g] > 1e-4:
                pr.attrs['POSITION'][g] = pr.attrs['POSITION'][g] + m3 @ to_gltf(P[start + g] - P0[start + g])
        start += n
        # (write() takes one primitive; with several, each is written in turn onto the file as it stands)
        write(j, binary, pr, os.path.join(out, name + '.glb'))
        if k + 1 < len(prims):
            j, binary = read_glb(os.path.join(out, name + '.glb'))
            mi2, pi2, _ = prims[k + 1]
            prims[k + 1] = (mi2, pi2, Prim(j, binary, mi2, j['meshes'][mi2]['primitives'][pi2]))
