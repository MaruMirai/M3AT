"""Carry a Basis move into the Body's shape keys where it never reached them.

2026-12-14: the hip ring 557-570 (the cleft top at 568, round the hips to the belly) had been moved on the Basis after
every key but Armoured was made, so each key (Fat, Male, ... and even Hands_Pig) still held those vertices where the
Basis used to have them: at any key's weight the ring slid back toward its old place (568 by 0.19 cells, toward the
belly), and the cleft's top went odd on every body type. The stale offset is read off a key that moves nothing there
(Hands_Pig) and taken off every key that holds it, so each key keeps only its own move.

Run it in Blender, in Object Mode, on Models/v2body.blend: from the Text Editor (Run Script) on the open file, or
  blender -b Models/v2body.blend --python anim_scripts/fix_stale_key_ring.py -- out.blend
It finds the vertices itself: any vertex that the inert keys (INERT) all move alike, by more than EPS. So it also does
for a later Basis edit that didn't reach the keys, outside the hands.
"""
import sys
import bpy
from mathutils import Vector

BODY = 'Body'
INERT = ('Hands_Pig', 'ElongatedFingers', 'WebbedPhalanges')   # keys that only move the hands
EPS = 1e-4   # Blender units
# Keys made after the Basis move, which already fit it (Armoured, 2026-12-12). Named, not guessed: a key with big moves
# of its own there (Fat) can't be told from one that holds the offset.
MADE_AFTER = ('Armoured',)
PASSES = 5


def stale_offsets(kb):
    """{vertex: offset} for vertices every inert key moves by the same amount (the Basis moved without them)."""
    basis = kb['Basis'].data
    out = {}
    for i in range(len(basis)):
        moves = [kb[k].data[i].co - basis[i].co for k in INERT]
        if moves[0].length > EPS and all((m - moves[0]).length < 1e-5 for m in moves[1:]):
            out[i] = moves[0].copy()
    return out


def neighbours(me):
    nb = {}
    for e in me.edges:
        a, b = e.vertices
        nb.setdefault(a, set()).add(b)
        nb.setdefault(b, set()).add(a)
    return nb


def mirror_of(basis, verts):
    """Each vertex's mirror (x negated) among verts, or itself on the middle line."""
    out = {}
    for i in verts:
        p = basis[i].co
        out[i] = min(verts, key=lambda j: (basis[j].co - Vector((-p.x, p.y, p.z))).length)
    return out


def fix(obj):
    """Per key and vertex, take the offset off where that puts the vertex in line with its neighbours' moves.

    Not every key holds it everywhere: Female and Humanoid were shaped at the cleft top (568) after the Basis move, so
    there the offset taken off made a bump (0.29 cells back against neighbours' 0.1-0.2), while Hulk's cleft top, left
    behind at 0.09 against neighbours' 0.23-0.42, was the dent. So each vertex keeps whichever of its two places is
    nearer its neighbours' mean move, passed over until settled; a vertex and its mirror choose together."""
    if bpy.context.object is obj and obj.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')   # key data edited in Edit Mode is overwritten on leaving it
    me = obj.data
    kb = me.shape_keys.key_blocks
    basis = kb['Basis'].data
    stale = stale_offsets(kb)
    print('stale vertices:', sorted(stale))
    if not stale:
        return stale
    nb = neighbours(me)
    mirror = mirror_of(basis, list(stale))
    for key in kb[1:]:
        if key.name in MADE_AFTER:
            print(f'  {key.name}: left (made after the Basis move)')
            continue
        old = {i: key.data[i].co - basis[i].co for i in stale}
        move = dict(old)
        def at(j):
            return move[j] if j in move else key.data[j].co - basis[j].co
        take = {i: True for i in stale}
        if key.name not in INERT:
            for _ in range(PASSES):
                for i in stale:
                    cost = [0.0, 0.0]   # kept, taken
                    for v in {i, mirror[i]}:
                        mean = sum((at(j) for j in nb[v]), Vector()) / len(nb[v])
                        cost[0] += (old[v] - mean).length
                        cost[1] += (old[v] - stale[v] - mean).length
                    for v in {i, mirror[i]}:
                        take[v] = cost[1] < cost[0]
                        move[v] = old[v] - stale[v] if take[v] else old[v]
        for i in stale:
            if take[i]:
                key.data[i].co = basis[i].co + old[i] - stale[i]
        kept = sorted(i for i in stale if not take[i])
        print(f'  {key.name}: offset taken off' + (f', kept at {kept}' if kept else ''))
    me.update()
    return stale


if __name__ == '__main__':
    fix(bpy.data.objects[BODY])
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if args:
        bpy.ops.wm.save_as_mainfile(filepath=args[0], copy=True)
        print('saved', args[0])
