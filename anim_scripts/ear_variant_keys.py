# Puts the cat ears' race variants on the rig as shape keys of Cat_Ears, so they can be seen and edited in Blender:
#   blender -b Models/pawnHumanRig.blend --python anim_scripts/ear_variant_keys.py -- [--force]
# (saves the .blend; close it in Blender first, or File > Revert after, so a save there doesn't drop the keys).
#
# Each variant is a shape key on the cat ears; export_cat.py writes every key the ears have as `key <name>` and `d` lines,
# and the game draws "ears.txt#<name>" as the cat ears with that key applied in full (CatEars.cs, EarsOf), each ear joint
# moved as its nearest vertex is, so the springs still bend the ear about its own joints:
#   kiiro  Kiiro's ears (and AFU's lovely cat ears): the tip pulled in, down and a little back, the top of the ear following
#          it, as Maru did by hand on 2026-11-30 (the tip moved with proportional editing, Smooth falloff, Connected).
#   maru   Maru's ears (and AFU's leopard cat ears): squished much further down over a wider reach, then 0.88 the size about
#          the root: a snow leopard's small rounded ears.
# Until 2026-11-30 these were worked out in the game (CatEars.cs, RaceEars, EarSquishes); this is that code ported, in the
# game's space (cells), so the keys made start exactly as the game drew them. A key already there is left alone (it may
# have been edited by hand) unless --force.
import heapq
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_cat

MESH, RIG = 'Cat_Ears', 'Cat_Ears_Rig'
# name: the tip's move in cells (in toward the head's middle, down, back), the reach of the falloff over the edges (cells)
# and the whole ear's size about its root after. As CatEars.cs had them.
VARIANTS = {
    'kiiro': dict(tip_in=0.00839, tip_down=0.01388, tip_back=0.00089, reach=0.0839, scale=1.0),
    'maru': dict(tip_in=0.006, tip_down=0.044, tip_back=0.002, reach=0.145, scale=0.88),
}


def squished(g, tris, joints, side_of, v):
    """The ears' vertices (game space, cells) squished by variant v, as CatEars.RaceEars did."""
    n = len(g)
    near = [set() for _ in range(n)]
    for t in tris:
        for k in range(3):
            a, b = t[k], t[(k + 1) % 3]
            near[a].add(b)
            near[b].add(a)
    far = [float('inf')] * n
    move = {}
    for side in ('L', 'R'):
        tip_joint = joints[side][-1]
        tip = min((i for i in range(n) if side_of[i] == side), key=lambda i: (g[i] - tip_joint).length_squared)
        far[tip] = 0.0
        sign = 1.0 if g[tip].x > 0 else -1.0 if g[tip].x < 0 else 0.0
        move[side] = Vector((-sign * v['tip_in'], -v['tip_down'], v['tip_back']))
    heap = [(0.0, i) for i in range(n) if far[i] == 0.0]
    done = [False] * n
    while heap:
        d, i = heapq.heappop(heap)
        if done[i]:
            continue
        done[i] = True
        for w in near[i]:
            dw = d + (g[i] - g[w]).length
            if dw < far[w]:
                far[w] = dw
                heapq.heappush(heap, (dw, w))
    share = []
    for i in range(n):
        t = min(max(1.0 - far[i] / v['reach'], 0.0), 1.0)
        share.append(t * t * (3.0 - 2.0 * t))
    out = [g[i] + move[side_of[i]] * share[i] for i in range(n)]
    if v['scale'] != 1.0:
        for side in ('L', 'R'):
            # The root joint moved as its nearest vertex did, then the ear scaled about it.
            r0 = joints[side][0]
            nearest = min((i for i in range(n) if side_of[i] == side), key=lambda i: (g[i] - r0).length_squared)
            root = r0 + move[side] * share[nearest]
            for i in range(n):
                if side_of[i] == side:
                    out[i] = root + (out[i] - root) * v['scale']
    return out


def main():
    force = '--force' in sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else False
    path = bpy.data.filepath
    # The cells per unit, from the posed body (which poses the rig: the file is opened again after, unposed).
    scale = export_cat.figure_scale()
    bpy.ops.wm.open_mainfile(filepath=path)
    o, rig = bpy.data.objects[MESH], bpy.data.objects[RIG]
    rigs = [x for x in bpy.data.objects if x.type == 'ARMATURE']
    was = {x: x.data.pose_position for x in rigs}
    for x in rigs:
        x.data.pose_position = 'REST'
    bpy.context.view_layer.update()
    try:
        m = o.matrix_world.copy()
        mi = m.inverted()
        g = [export_cat.game(m @ v.co, scale) for v in o.data.vertices]
        o.data.calc_loop_triangles()
        tris = [tuple(t.vertices) for t in o.data.loop_triangles]
        joints = {}
        for side in ('L', 'R'):
            chain = export_cat.ear_chain(rig, side)
            joints[side] = [export_cat.game(rig.matrix_world @ b.head_local, scale) for b in chain] + \
                           [export_cat.game(rig.matrix_world @ chain[-1].tail_local, scale)]
        side_of = ['L' if (m @ v.co).x > 0.0 else 'R' for v in o.data.vertices]
        if o.data.shape_keys is None:
            o.shape_key_add(name='Basis', from_mix=False)
        blocks = o.data.shape_keys.key_blocks
        for name, v in VARIANTS.items():
            if name in blocks and not force:
                print('EARKEY %s: already there, left alone (--force to make it again)' % name)
                continue
            key = blocks.get(name) or o.shape_key_add(name=name, from_mix=False)
            key.value = 0.0
            for i, p in enumerate(squished(g, tris, joints, side_of, v)):
                world = Vector((-p.x, -p.z, p.y)) / scale   # export_cat.game undone
                key.data[i].co = mi @ world
            print('EARKEY %s: made' % name)
    finally:
        for x, p in was.items():
            x.data.pose_position = p
        bpy.context.view_layer.update()
    bpy.ops.wm.save_mainfile()


if __name__ == '__main__':
    main()
