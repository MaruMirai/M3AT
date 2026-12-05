# Mends shape keys that missed a Basis edit (2026-12-03, the v2 crotch).
#
# Blender 5.2 carries a Basis move made in Edit Mode into the other keys only
# while the session has added no vertices: after a subdivide or knife in the
# same Edit Mode session every later Basis move stays in the Basis alone (tested;
# deleting vertices doesn't do it). Leaving Edit Mode before moving avoids it.
#
# What was missed shows in a key that should be zero there (a hand-only key at
# the crotch): its offset is minus the missed move. Vertices where that key moves
# but shouldn't are found in a box; each key's offset there is then blended from
# the neighbours (harmonic), not given its old offset back, because the old
# offsets were made for the old shape (put back as they were, Fat's crotch fell
# below its ring and flipped 12 faces against 8).
#
#   blender -b <in.blend> --python fix_missed_basis_moves.py -- <out.blend> [ref key] [zmax] [xmax] [--sides Fat,Hulk,Babylimbs]
# Default reference Hands_Pig; box z < 14, |x| < 3.5 (body units). Writes a copy.
#
# --sides: in the keys named, keep the thighs and crotch from crossing the middle
# line (each vertex at least half its Basis distance from it, up to 0.1), and move
# 101/295, which sit 0.09 from the midline vertex 16, halfway with 16 front-to-back
# and up-down, so the slivers between them don't turn over. Fat's inner thighs
# (420/429) crossed by 0.3, 101/295 by 0.22.
import bpy, sys
import numpy as np

args = sys.argv[sys.argv.index('--') + 1:]
sides = []
if '--sides' in args:
    k = args.index('--sides')
    sides = args[k + 1].split(',')
    del args[k:k + 2]
out = args[0]
ref = args[1] if len(args) > 1 else 'Hands_Pig'
zmax = float(args[2]) if len(args) > 2 else 14.0
xmax = float(args[3]) if len(args) > 3 else 3.5

ob = bpy.data.objects['Body']
bpy.context.view_layer.objects.active = ob
if ob.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')   # saved in Edit Mode, the edit copy would be written over our change
me = ob.data
n = len(me.vertices)

def coords(kb):
    a = np.zeros(n * 3)
    kb.data.foreach_get('co', a)
    return a.reshape(-1, 3)

keys = me.shape_keys.key_blocks
basis = coords(keys[0])
missed = coords(keys[ref]) - basis
moved = np.linalg.norm(missed, axis=1) > 1e-5
S = [i for i in range(n) if moved[i] and basis[i, 2] < zmax and abs(basis[i, 0]) < xmax]
print('vertices that missed the Basis move:', S)

nb = [[] for _ in range(n)]
for e in me.edges:
    i, j = e.vertices
    nb[i].append(j)
    nb[j].append(i)

for kb in keys[1:]:
    off = coords(kb) - basis
    off[S] -= missed[S]          # what Blender would have done
    for _ in range(2000):        # then blend from the neighbours
        for i in S:
            off[i] = off[nb[i]].mean(0)
    for i in S:
        kb.data[i].co = basis[i] + off[i]

for name in sides:
    kb = keys[name]
    P = coords(kb)
    o16 = P[16] - basis[16]
    for i in (101, 295):
        o = P[i] - basis[i]
        o[1:] = 0.5 * o[1:] + 0.5 * o16[1:]
        P[i] = basis[i] + o
    for i in range(n):
        xb = basis[i, 0]
        if abs(xb) < 1e-4:
            continue
        least = min(0.5 * abs(xb), 0.1)
        side = 1.0 if xb > 0 else -1.0
        if P[i, 0] * side < least:
            P[i, 0] = side * least
    kb.data.foreach_set('co', P.reshape(-1))

bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
print('saved', out)
