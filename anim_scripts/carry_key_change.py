"""Carry a change to some of the body's keys (the Basis kept) into the garments' own copies of those keys, in place.

    blender -b Models/v2body.blend --python anim_scripts/carry_key_change.py -- <before.blend> <out folder> [garment ...] [--check] [--from folder]

2026-12-15: the Humanoid key's shoulders were shifted in along the arm and the Female key's (and Humanoid_Female's)
narrowed (anim_scripts/stylized/shoulders_in.py). Most garments carry their own copies of the body's keys (the
loop-cut ones copy every key; the hard armours, pauldrons and head wear have their own style keys, the armours' with
hand fixes on top: the collar squash, the pauldrons' stretch), and an own key wins at export, so the change didn't
reach them. A rebuild or a style refit would, but would lose the hand fixes. Here each own key named like a body key
that changed gains the body's change at the place under each garment point (its nearest point on the body at rest,
the export's own fit; the Basis didn't change, so neither did the places): for a smooth change such as these shifts
that is what a refit gives, and everything else in the key stays. Keys that are all zero aren't touched (the export
fits them from the body). Unlike fix_stale_garment_keys.py (a stale offset, measured on each garment) this is for a
deliberate change to the body's keys, taken whole.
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
EPS = 1e-6   # body units: a key or change under this is none (the export's own limit)
# Head wear rides the head bone alone (the export's "spine.006 weights"), and the head is another object: a hat's
# nearest body point is a shoulder's top, which tells nothing of it. Left out unless named; the list from the
# 2026-12-15 export's log.
HEAD_WEAR = {n.lower() for n in '''AdvancedHelmet AirwireHeadset ArrayHeadset AuthorityCap Beret Blindfold BowlerHat
    CE_AdvancedNightVision CE_SimpleNightVision ClothMask Coronet CowboyHat Crown CrownStellic CultistMask EltexSkullcap
    Flophat GasMask Glasses Goggles Gunlink Hairband HatLadies HatTop Headwrap IntegratorHeadset MaidHeaddress
    PsychicFoilHelmet PsyfocusHelmet Ribbon Shadecone SimpleHelmet Slicecap Sunglasses Tailcap TortureCrown
    TribalHeaddress Tuque VisageMask WarMask WarVeil'''.split()}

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
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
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
CHANGE = {k: KEYS[k] - OLD_KEYS[k] for k in KEYS if k != 'Basis' and k in OLD_KEYS
          and np.abs(KEYS[k] - OLD_KEYS[k]).max() > EPS}
print('carry_key_change.py: body keys changed:', ', '.join('%s (at most %.3f)' % (k, np.linalg.norm(d, axis=1).max())
                                                       for k, d in CHANGE.items()))
TREE = BVHTree.FromPolygons([tuple(p) for p in BASIS], TRIS.tolist())


def under(points):
    """(triangle corners, weights) of the body's place under each point, as the export fits."""
    out = []
    for p in points:
        loc, _, ti, _ = TREE.find_nearest(tuple(p))
        tri = TRIS[ti]
        out.append((tri, np.array(poly_3d_calc([Vector(BASIS[i]) for i in tri], loc))))
    return out


os.makedirs(out_folder, exist_ok=True)
done = []
for fname in sorted(os.listdir(GARMENTS)):
    if not fname.lower().endswith('.glb'):
        continue
    stem = os.path.splitext(fname)[0]
    if only and stem.lower() not in only:
        continue
    if not only and stem.lower() in HEAD_WEAR:
        continue
    j, binary = read_glb(os.path.join(GARMENTS, fname))
    changed, moved = [], {}
    for mi, mesh in enumerate(j['meshes']):
        for prim in mesh['primitives']:
            if 'POSITION' not in prim['attributes']:
                continue
            pr = Prim(j, binary, mi, prim)
            names = {n: ti for ti, n in enumerate(pr.names) if n in CHANGE and 'POSITION' in pr.targets[ti]
                     and np.linalg.norm(pr.targets[ti]['POSITION'], axis=1).max() > EPS}
            if not names:
                continue
            M = world_matrix(j, mi)
            m3 = np.linalg.inv(M[:3, :3])
            P = to_blender(pr.attrs['POSITION'] @ M[:3, :3].T + M[:3, 3]) - WORLD
            places = under(P)
            for name, ti in names.items():
                add = np.array([w @ CHANGE[name][t] for t, w in places])
                if np.abs(add).max() < EPS:
                    continue
                pr.targets[ti]['POSITION'] += to_gltf(add) @ m3.T
                moved[name] = max(moved.get(name, 0.0), float(np.linalg.norm(add, axis=1).max()))
            changed.append(pr)
    if not moved:
        continue
    done.append((stem, moved))
    if not check:
        path = os.path.join(out_folder, fname)
        jj, bb = j, binary
        for pr in changed:
            write(jj, bb, pr, path)
            jj, bb = read_glb(path)
for stem, moved in done:
    print('CARRIED %-26s %s' % (stem, ', '.join('%s %.3f' % kv for kv in sorted(moved.items()))))
print('carry_key_change.py: %d garments %s' % (len(done), 'would change' if check else 'written to ' + out_folder))
