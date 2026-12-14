"""Carry fix_stale_key_ring.py's key fix into the garments' own keys, in place in each .glb.

    blender -b Models/v2body.blend --python anim_scripts/fix_stale_garment_keys.py -- <before.blend> <out folder> [garment ...] [--check] [--from folder]

2026-12-14: the body's hip ring (557-570) held an old Basis in every key, and the garments built on those keys copied
it, each its own way: the body-faced ones (shirts, trousers) vertex for vertex (0.193 at the cleft top), the coats as
a smoothed spread (0.05-0.07 over several vertices), the vests on the triangles above the ring (0.024). follow_body.py
carries a change by each garment point's place on the body, which suits the first kind only (it put the full 0.193 on
the coats, which held 0.07 there). So the offset is measured on each garment instead: its hand-only keys (INERT) move
nothing at the hips but by the copied offset, so their move there is that garment's share of it, however the garment's
keys were made. Each other key loses that share scaled by how much of the offset the body's same key gave up nearby
(fix_stale_key_ring.py kept it in Female and Humanoid at the cleft top, and in all of Armoured): per garment vertex,
the body's ring vertices weighted by nearness (1 / (d^2 + SOFT^2)), r = sum w c.S / sum w S.S, with S the body's
offset and c what the key gave up. Garment keys that are all zero (the export fits them from the body) aren't touched,
nor is the rest shape. The before body is the one from before fix_stale_key_ring.py (the after is the open file).
"""
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd())
from glb_edit import Prim, read_glb, to_blender, to_gltf, world_matrix, write

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
GARMENTS = os.path.join(os.path.dirname(HERE), 'Models', 'garments')
INERT = ('Hands_Pig', 'ElongatedFingers', 'WebbedPhalanges')   # keys that only move the hands
EPS = 1e-5         # body units: moves under this count as none
HIPS_X = 5.0       # body units: a garment vertex counts as at the hips within this of the middle ...
HIPS_Z = (8.0, 16.5)   # ... and between these heights (the hands hang outside it, so their own moves aren't taken)
SOFT = 0.5         # body units: the nearness weights' softening

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
check = '--check' in argv
argv = [a for a in argv if a != '--check']
if '--from' in argv:
    i = argv.index('--from')
    GARMENTS = os.path.abspath(argv[i + 1])
    del argv[i:i + 2]
if len(argv) < 2:
    sys.exit('usage: ... -- <before.blend> <out folder> [garment ...] [--check] [--from folder]')
before_path, out_folder = os.path.abspath(argv[0]), os.path.abspath(argv[1])
only = {a.lower() for a in argv[2:]}


def body_keys():
    body = bpy.data.objects['Body']
    kb = body.data.shape_keys.key_blocks
    body.data.calc_loop_triangles()
    tris = np.array([tuple(t.vertices) for t in body.data.loop_triangles], dtype=int)
    return ({k.name: np.array([tuple(d.co) for d in k.data], dtype=float) for k in kb},
            np.array(body.matrix_world)[:3, 3], tris)


current = bpy.data.filepath
KEYS, WORLD, TRIS = body_keys()
bpy.ops.wm.open_mainfile(filepath=before_path)
OLD_KEYS, OLD_WORLD, _ = body_keys()
bpy.ops.wm.open_mainfile(filepath=current)
assert np.allclose(WORLD, OLD_WORLD), 'the body was moved'
BASIS = KEYS['Basis']
assert np.allclose(BASIS, OLD_KEYS['Basis']), 'the Basis changed: this carries key changes only (follow_body.py)'
# The body's stale offset, as the inert keys held it before the fix, and what each key gave up of it.
S_ALL = OLD_KEYS[INERT[0]] - BASIS
RING = np.nonzero(np.linalg.norm(S_ALL, axis=1) > 1e-4)[0]   # as fix_stale_key_ring.py finds them
RING = np.array([i for i in RING if all(np.allclose(OLD_KEYS[k][i], OLD_KEYS[INERT[0]][i], atol=EPS) for k in INERT)])
S = S_ALL[RING]
GAVE = {k: OLD_KEYS[k][RING] - KEYS[k][RING] for k in KEYS if k != 'Basis' and k in OLD_KEYS}
print('fix_stale_garment_keys.py: body ring', RING.tolist())


TREE = BVHTree.FromPolygons([tuple(p) for p in BASIS], TRIS.tolist())


def under(points):
    """(triangle corners, weights) of the body's place under each point, as the export fits."""
    out = []
    for p in points:
        loc, _, ti, _ = TREE.find_nearest(tuple(p))
        tri = TRIS[ti]
        out.append((tri, np.array(poly_3d_calc([Vector(BASIS[i]) for i in tri], loc))))
    return out


def made_before(move, places, key):
    """Whether the garment's key (body space, at the places) is nearer the old body's under it than the new one's: a
    key copied or made before the Basis moved. One made after (the trousers' Humanoid corrections, remade 2026-12-12)
    is left as it is: taking the offset off it put an error in (0.008 cells at the cleft top)."""
    old = np.array([w @ (OLD_KEYS[key][t] - BASIS[t]) for t, w in places])
    new = np.array([w @ (KEYS[key][t] - BASIS[t]) for t, w in places])
    # (a tie, where the body's key didn't change there (Female at the cleft top), counts as before: share() then gives
    # the little it did give up round the ring)
    return np.linalg.norm(move - old, axis=1).sum() <= np.linalg.norm(move - new, axis=1).sum() + 1e-6


STRONG = 0.5   # made_before() looks only where the garment holds at least this share of its largest offset: where it
               # holds a trace, neither body is near a key made otherwise (a style fit), and the sum went by noise


def share(points, key):
    """Each point's share (0..1) of the offset the body's key gave up near it."""
    d2 = ((points[:, None, :] - BASIS[RING][None]) ** 2).sum(2)
    w = 1.0 / (d2 + SOFT ** 2)
    return (w * (GAVE[key] * S).sum(1)).sum(1) / (w * (S * S).sum(1)).sum(1)


os.makedirs(out_folder, exist_ok=True)
done = []
for fname in sorted(os.listdir(GARMENTS)):
    if not fname.lower().endswith('.glb'):
        continue
    stem = os.path.splitext(fname)[0]
    if only and stem.lower() not in only:
        continue
    j, binary = read_glb(os.path.join(GARMENTS, fname))
    changed, most, keys_done, kept = [], 0.0, set(), set()
    for mi, mesh in enumerate(j['meshes']):
        for prim in mesh['primitives']:
            if 'POSITION' not in prim['attributes']:
                continue
            pr = Prim(j, binary, mi, prim)
            names = {n: ti for ti, n in enumerate(pr.names) if n and 'POSITION' in pr.targets[ti]}
            if not all(k in names for k in INERT):
                continue
            M = world_matrix(j, mi)
            m3 = np.linalg.inv(M[:3, :3])
            P = to_blender(pr.attrs['POSITION'] @ M[:3, :3].T + M[:3, 3]) - WORLD
            # The garment's own offset (body space): its inert keys' move at the hips, where all three agree.
            inert = [to_blender(pr.targets[names[k]]['POSITION'] @ M[:3, :3].T) for k in INERT]
            at = (np.abs(P[:, 0]) < HIPS_X) & (P[:, 2] > HIPS_Z[0]) & (P[:, 2] < HIPS_Z[1]) \
                & (np.linalg.norm(inert[0], axis=1) > EPS) \
                & np.all([np.abs(m - inert[0]).max(1) < EPS for m in inert[1:]], axis=0)
            g = np.nonzero(at)[0]
            if not len(g):
                continue
            Sg = inert[0][g]
            most = max(most, float(np.linalg.norm(Sg, axis=1).max()))
            places = under(P[g])
            for name, ti in names.items():
                tgt = pr.targets[ti]['POSITION']
                if name not in GAVE or not np.linalg.norm(tgt, axis=1).max() > 1e-6:
                    continue   # not a body key, or none (the export fits it: its test, write_garment, under 1e-6 a vertex)
                strong = np.linalg.norm(Sg, axis=1) >= STRONG * np.linalg.norm(Sg, axis=1).max()
                if name not in INERT and not made_before(to_blender(tgt[g[strong]] @ M[:3, :3].T),
                                                         [p for p, on in zip(places, strong) if on], name):
                    kept.add(name)
                    continue
                r = 1.0 if name in INERT else share(P[g], name)
                fix = Sg * np.asarray(r).reshape(-1, 1)
                if np.abs(fix).max() < EPS:
                    continue
                tgt[g] -= to_gltf(fix) @ m3.T
                keys_done.add(name)
            changed.append(pr)
    if not changed:
        continue
    done.append((stem, most, sorted(keys_done), sorted(kept)))
    if not check:
        path = os.path.join(out_folder, fname)
        jj, bb = j, binary
        for pr in changed:
            write(jj, bb, pr, path)
            jj, bb = read_glb(path)
for stem, most, keys, kept in done:
    print('FIXED   %-24s offset at most %.4f, keys: %s%s' % (stem, most, ' '.join(keys),
          ('; made after the move, left: ' + ' '.join(kept)) if kept else ''))
print('fix_stale_garment_keys.py: %d garments %s' % (len(done), 'would change' if check else 'written to ' + out_folder))
