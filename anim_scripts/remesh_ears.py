"""Rebuilds a pair of upright ears as a clean ring mesh, keeping their shape, weights and bones.

    blender -b <rig .blend> --python anim_scripts/remesh_ears.py -- [--ears Cat_Ears_Gene] [--rig Cat_Ears_Rig]
        [--rings 7] [--side 4] [--fit 8] [--keep-old] <out.blend>

The left ear (Blender's +x) is sliced across its bone chain (Ear.L, Ear.L.001, ...) at `--rings` heights, each slice
a crescent: the cup in front and the back behind, meeting at the two rim corners (the slice's ends across the ear).
Each crescent is resampled to the corners plus `--side` points along the back and `--side` along the cup, so every
ring has the same points and the rim corners line up as one edge from root to tip. Rings are joined with quads, closed
at the top with a fan to the ear's tip, and capped at the root (inside the head). Some rings fall on the joints, so the
ear bends between rows of vertices. The right ear is the left mirrored.

Weights come from the old mesh by nearest-face interpolation (a Data Transfer modifier, applied); the cup's vertices
and the rim corners are put in the `inner` group, which export_cat.py writes and EarLining.cs takes as the lining in
place of guessing it from what faces forward. The old mesh is renamed `<ears>_old` and hidden (deleted unless
--keep-old). Run fit_floppy_ears.py and weight_floppy_ears.py after (--ears/--rig) only if the bones should be refitted;
the weights carried over already follow them.
"""
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

TIP_SHARE = 0.9       # the last ring this far up the ear (of root to tip); the tip vertex closes it


def args():
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    opts = {'ears': 'Cat_Ears_Gene', 'rig': 'Cat_Ears_Rig', 'rings': 7, 'side': 4, 'fit': 0, 'keep': False, 'out': None}
    i = 0
    while i < len(a):
        if a[i] == '--ears':
            opts['ears'] = a[i + 1]; i += 2
        elif a[i] == '--rig':
            opts['rig'] = a[i + 1]; i += 2
        elif a[i] == '--rings':
            opts['rings'] = int(a[i + 1]); i += 2
        elif a[i] == '--side':
            opts['side'] = int(a[i + 1]); i += 2
        elif a[i] == '--fit':
            opts['fit'] = int(a[i + 1]); i += 2
        elif a[i] == '--keep-old':
            opts['keep'] = True; i += 1
        else:
            opts['out'] = a[i]; i += 1
    return opts


def left_triangles(o):
    """The left ear's triangles in world space, as an (n, 3, 3) array."""
    m = o.data
    m.calc_loop_triangles()
    W = o.matrix_world
    vs = np.array([tuple(W @ v.co) for v in m.vertices])
    tris = np.array([t.vertices[:] for t in m.loop_triangles])
    left = vs[tris].mean(axis=1)[:, 0] > 0.0
    return vs[tris[left]], vs[np.unique(tris[left])]


def chain(rig, side='L'):
    bones = [rig.data.bones['Ear.%s' % side]]
    while 'Ear.%s.%03d' % (side, len(bones)) in rig.data.bones:
        bones.append(rig.data.bones['Ear.%s.%03d' % (side, len(bones))])
    W = rig.matrix_world
    return [np.array(W @ b.head_local) for b in bones] + [np.array(W @ bones[-1].tail_local)]


def slice_loop(tris, origin, normal):
    """The largest closed loop where the plane through origin with this normal cuts the triangles."""
    d = (tris - origin) @ normal                       # (n, 3) signed distances
    segs = []
    for t, dist in zip(tris, d):
        pts = []
        for i in range(3):
            j = (i + 1) % 3
            if (dist[i] > 0) != (dist[j] > 0):
                s = dist[i] / (dist[i] - dist[j])
                pts.append(t[i] + s * (t[j] - t[i]))
        if len(pts) == 2:
            segs.append(pts)
    if not segs:
        return None
    # Chain the segments end to end by nearest ends.
    segs = [list(s) for s in segs]
    loops = []
    while segs:
        loop = segs.pop()
        grown = True
        while grown and segs:
            grown = False
            end = loop[-1]
            best, bi, flip = 1e9, -1, False
            for k, s in enumerate(segs):
                for f, p in ((False, s[0]), (True, s[1])):
                    dd = np.linalg.norm(p - end)
                    if dd < best:
                        best, bi, flip = dd, k, f
            if best < 1e-4 * (1 + np.linalg.norm(end)):
                s = segs.pop(bi)
                loop.append(s[0] if flip else s[1])
                grown = True
        loops.append(np.array(loop[:-1] if np.linalg.norm(loop[0] - loop[-1]) < 1e-6 else loop))
    return max(loops, key=lambda l: np.linalg.norm(np.diff(l, axis=0), axis=1).sum())


def resample(path, n):
    """n points evenly along an open path by length, its ends excluded."""
    seg = np.linalg.norm(np.diff(path, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    want = np.linspace(0, s[-1], n + 2)[1:-1]
    return np.array([np.interp(want, s, path[:, i]) for i in range(3)]).T


TURN_WEIGHT = 1.0      # how much the outline's turning counts against its length in spacing a ring's points (0: by length)


def bent(path, side):
    """`side` points along an open path, its ends excluded, spaced evenly by length plus turning (TURN_WEIGHT): each
    radian the outline turns counts as that share of the path's length, so points gather where it bends (the cat ear's
    head-side flap curling forward, its rounded end) and the bends keep their shape in every ring. As the slices up the
    ear are alike, the same point falls on the same bend in each, an edge loop up the ear."""
    if len(path) < 3:
        return resample(path, side)
    seg = np.linalg.norm(np.diff(path, axis=0), axis=1)
    d = np.diff(path, axis=0)
    d = d / np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
    turn = np.arccos(np.clip((d[:-1] * d[1:]).sum(axis=1), -1, 1))   # at each inner point
    length = seg.sum()
    # Each segment carries its length and half the turn at either end.
    cost = seg.copy()
    cost[:-1] += 0.5 * TURN_WEIGHT * length * turn / np.pi
    cost[1:] += 0.5 * TURN_WEIGHT * length * turn / np.pi
    s = np.concatenate([[0], np.cumsum(cost)])
    want = np.linspace(0, s[-1], side + 2)[1:-1]
    return np.array([np.interp(want, s, path[:, i]) for i in range(3)]).T


def crescent(loop, across, front, side):
    """The ring: outer rim corner, the back's points, inner rim corner, the cup's points; and which are the cup."""
    # The rim corners: the slice's two points furthest apart (its ends, a hooked slice's too), the outer one being the
    # one further across, away from the head.
    gap = np.linalg.norm(loop[:, None, :] - loop[None, :, :], axis=2)
    i0, i1 = np.unravel_index(int(np.argmax(gap)), gap.shape)
    if loop[i0] @ across < loop[i1] @ across:
        i0, i1 = i1, i0
    i0, i1 = int(i0), int(i1)
    n = len(loop)
    one = np.array([loop[(i0 + k) % n] for k in range(((i1 - i0) % n) + 1)])          # i0 -> i1 one way round
    two = np.array([loop[(i1 + k) % n] for k in range(((i0 - i1) % n) + 1)])          # i1 -> i0 the other way
    # The cup is the half lying further toward the front. The ring goes outer corner, back (outer to inner), inner
    # corner, cup (inner to outer), so the back runs i0 -> i1 and the cup i1 -> i0 whichever half each is.
    if one.mean(axis=0) @ front > two.mean(axis=0) @ front:
        back, cup = two[::-1], one[::-1]
    else:
        back, cup = one, two
    ring = [loop[i0]] + list(bent(back, side)) + [loop[i1]] + list(bent(cup, side))
    is_cup = [True] + [False] * side + [True] + [True] * side
    return np.array(ring), is_cup


def build(opts):
    old = bpy.data.objects[opts['ears']]
    rig = bpy.data.objects[opts['rig']]
    tris, verts = left_triangles(old)
    joints = chain(rig)
    root, tipj = joints[0], joints[-1]
    axis = (tipj - root) / np.linalg.norm(tipj - root)
    rel = verts - root
    h = rel @ axis
    lo, hi = h.min(), h.max()
    tip = verts[int(np.argmax(h))]
    flat = rel - np.outer(h, axis)
    # The ear's flat way: least spread across the axis is its thickness, most is across it.
    _, _, vt = np.linalg.svd(flat - flat.mean(axis=0), full_matrices=False)
    across = vt[0] - axis * (vt[0] @ axis)
    across /= np.linalg.norm(across)
    if across[0] < 0:
        across = -across                                # toward +x: away from the head for the left ear
    front = np.array([0.0, -1.0, 0.0])                  # Blender's front
    # Ring heights: the joints that lie inside the ear, and evenly between, from just above the root to near the tip.
    joint_h = sorted(float((j - root) @ axis) for j in joints[1:-1])
    want = np.linspace(lo + 0.03 * (hi - lo), lo + TIP_SHARE * (hi - lo), opts['rings'])
    for jh in joint_h:                                  # snap the nearest ring onto each joint
        if lo < jh < hi:
            k = int(np.argmin(np.abs(want - jh)))
            want[k] = jh
    want = np.sort(want)
    rings, cups = [], None
    for t in want:
        loop = slice_loop(tris, root + axis * t, axis)
        if loop is None or len(loop) < 4:
            print('EARS no slice at %.3f' % t)
            continue
        ring, cups = crescent(loop, across, front, opts['side'])
        rings.append(ring)
    print('EARS %d rings of %d (heights %s)' % (len(rings), len(rings[0]), ', '.join('%.2f' % ((t - lo) / (hi - lo)) for t in want)))
    # Root centre for the cap.
    cap = rings[0].mean(axis=0) - axis * 0.02 * (hi - lo)
    # Assemble the left ear: rings, then the tip, then the cap's centre.
    V = [p for r in rings for p in r]
    n = len(rings[0])
    tip_i = len(V); V.append(tip)
    cap_i = len(V); V.append(cap)
    F = []
    for r in range(len(rings) - 1):
        for k in range(n):
            a, b = r * n + k, r * n + (k + 1) % n
            F.append((a, b, b + n, a + n))
    top = (len(rings) - 1) * n
    for k in range(n):
        F.append((top + k, top + (k + 1) % n, tip_i))
    for k in range(n):
        F.append((cap_i, (k + 1) % n, k))
    inner = [r * n + k for r in range(len(rings)) for k in range(n) if cups[k]] + [tip_i]
    V = fit(np.array(V), F, tris, opts['fit'])
    return V, F, inner, old


FIT_SAMPLES = 4000     # points sampled over the old ear's surface for the fit
FIT_STEP = 0.6         # share of each pass's correction applied


def fit(V, F, tris, passes):
    """Moves the new vertices so the new surface lies across the old one rather than inside it: each pass, every sample
    of the old surface finds its nearest point on the new one, and the gap is shared out to that face's corners (the
    nearer a corner, the more); each vertex moves FIT_STEP of its average share. The vertices sit on the old surface to
    begin with, so the straight edges between them cut inside its curves; fitted, they stand a little out from it and
    the faces cross it, keeping its roundness (a least-squares fit, as a cage is fitted to a scan). The rings stay
    rings: the moves are small and mostly outward."""
    if passes <= 0:
        return V
    from mathutils.bvhtree import BVHTree
    # Samples spread by area over the old triangles.
    a = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2
    rng = np.random.default_rng(1)
    pick = rng.choice(len(tris), FIT_SAMPLES, p=a / a.sum())
    u, v = rng.random(FIT_SAMPLES), rng.random(FIT_SAMPLES)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    t = tris[pick]
    samples = t[:, 0] + u[:, None] * (t[:, 1] - t[:, 0]) + v[:, None] * (t[:, 2] - t[:, 0])
    for _ in range(passes):
        tree = BVHTree.FromPolygons([Vector(p) for p in V], F)
        move = np.zeros_like(V)
        weight = np.zeros(len(V))
        for p in samples:
            loc, _, face, _ = tree.find_nearest(Vector(p))
            if face is None:
                continue
            gap = p - np.array(loc)
            corners = F[face]
            d = np.array([np.linalg.norm(V[c] - np.array(loc)) for c in corners])
            w = 1.0 / np.maximum(d, 1e-6)
            w /= w.sum()
            for c, wc in zip(corners, w):
                move[c] += wc * gap
                weight[c] += wc
        has = weight > 0
        V[has] += FIT_STEP * move[has] / weight[has][:, None]
    return V


def make_object(V, F, inner, old, keep):
    """The new ears (left and mirrored right) as an object in the old one's place, weights carried from it."""
    nl = len(V)
    Vr = V * np.array([-1.0, 1.0, 1.0])
    allV = np.concatenate([V, Vr])
    allF = list(F) + [tuple(nl + i for i in reversed(f)) for f in F]
    inv = old.matrix_world.inverted()
    me = bpy.data.meshes.new(old.data.name + '_clean')
    me.from_pydata([tuple(inv @ Vector(p)) for p in allV], [], allF)
    me.update()
    # Outward normals: the ring order may wind either way.
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    for s in old.data.materials:
        me.materials.append(s)
    name = old.name
    old.name = name + '_old'
    new = bpy.data.objects.new(name, me)
    for c in old.users_collection:
        c.objects.link(new)
    new.parent = old.parent
    new.parent_type = old.parent_type
    new.parent_bone = old.parent_bone
    new.matrix_parent_inverse = old.matrix_parent_inverse.copy()
    new.matrix_basis = old.matrix_basis.copy()
    for g in old.vertex_groups:
        new.vertex_groups.new(name=g.name)
    dt = new.modifiers.new('carry', 'DATA_TRANSFER')
    dt.object = old
    dt.use_vert_data = True
    dt.data_types_verts = {'VGROUP_WEIGHTS'}
    dt.vert_mapping = 'POLYINTERP_NEAREST'
    dt.layers_vgroup_select_src = 'ALL'
    dt.layers_vgroup_select_dst = 'NAME'
    bpy.context.view_layer.objects.active = new
    with bpy.context.temp_override(object=new, active_object=new):
        bpy.ops.object.modifier_apply(modifier=dt.name)
    # Keep each vertex on its own side's bones only.
    for v in new.data.vertices:
        side = 'L' if (new.matrix_world @ v.co).x > 0 else 'R'
        for e in list(v.groups):
            gname = new.vertex_groups[e.group].name
            if gname.startswith('Ear.') and gname.split('.')[1] != side:
                new.vertex_groups[e.group].remove([v.index])
    arm = new.modifiers.new('Armature', 'ARMATURE')
    am = next((m for m in old.modifiers if m.type == 'ARMATURE'), None)
    arm.object = am.object if am else bpy.data.objects.get(old.parent.name if old.parent else '')
    g = new.vertex_groups.new(name='inner')
    g.add(inner + [nl + i for i in inner], 1.0, 'REPLACE')
    if keep:
        old.hide_set(True); old.hide_render = True
        old.modifiers.clear() if False else None
    else:
        bpy.data.objects.remove(old)
    print('EARS new %s: %d vertices, %d faces (%d triangles), %d in the lining' % (
        new.name, len(me.vertices), len(me.polygons), sum(len(p.vertices) - 2 for p in me.polygons), 2 * len(inner)))
    return new


def main():
    opts = args()
    V, F, inner, old = build(opts)
    make_object(V, F, inner, old, opts['keep'])
    if opts['out']:
        bpy.ops.wm.save_as_mainfile(filepath=opts['out'], copy=True)
        print('EARS saved', opts['out'])


main()
