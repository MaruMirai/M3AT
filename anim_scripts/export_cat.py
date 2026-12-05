# Writes the animal parts the game draws (ears, tails, wings, horns: Source/CatEars.cs, CatTail.cs, RaceTails.cs, Horns.cs) from
# the meshes on the rig. Which parts there are, and the files they go to, is animal_parts.py's list (each mesh's m3at_file).
#   blender -b <copy of the rig .blend> --python anim_scripts/export_cat.py -- "M3AT: Maru's 3D Animated Toons/Models/chibi"
# export_frames.py calls write() too, so a full export brings them up to date.
#
# The parts are not garments: each keeps a small armature of its own (<mesh>_Rig), parented to a bone of the
# metarig, and is skinned to that armature by vertex groups named for its bones. Only those groups are read (any other is
# left behind). The game moves the bones itself, so the clips never see them; the file says where each joint sits at rest.
#
# ears_cat.txt, ears_pig.txt, ears_floppy.txt (the game's model space, riding the head bone as hair does):
#   v x y z, f a b c       a vertex and a triangle, as the garments have them
#   ear s b x y z          side s (L, R): joint b's rest place (the root of each bone from Ear.s down, then the tip)
#   ew i s b w ...         vertex i's weights on those joints
#   inner i ...            the lining's vertices, if the mesh has a vertex group named `inner`
#   key name, d i x y z    a shape key of the mesh and each vertex's move by it: on the cat ears a race's variant of them
#                          ("ears_cat.txt#<name>", anim_scripts/ear_variant_keys.py), drawn with the key in full
# tail_cat.txt (riding the hips):
#   v, f                   as above
#   tail b x y z           joint b's rest place, from the root down; the last is the tip
#   tw i b w ...           vertex i's weights on the bones (b the joint it turns about)
# every other ears_*, tail_* and wing_* the same way (a wing as a tail on another bone), with shape keys, and on a tail an
#                          inner group (its tip), bone, mirror and plain lines, and an image's places (texture, t lines:
#                          m3at_texture)
# horns_*:                 make_horns.py's form (v, f, horn, root), with shape keys
# A rig without Furry_Tail and no tail_furry.txt gets one made from the cat tail (fur_tail.py).
# All but those with an image of their own are untextured: the game colours them.
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import animal_parts
import fur_tail
import walk

FIGURE_HEIGHT = 1.25   # as export_frames.py's
TAIL, TAIL_RIG = 'Cat_Tail', 'Cat_Tail_Rig'   # the furry tail's source when make_fluffy_tail.py hasn't made it
TAIL_END = 'Tail.008_end'   # a stub on the last bone: its weights count for the bone before it
LINING_GROUP = 'inner'
WEIGHT_LEAST = 1e-4


def figure_scale():
    """Cells per Blender unit: the posed body's top at FIGURE_HEIGHT, as export_frames.py has it."""
    walk.apply_pose(walk.stand_pose())
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    top = 0.0
    for o in walk.body_parts():
        me = o.evaluated_get(dg).to_mesh()
        top = max(top, max((o.matrix_world @ v.co).z for v in me.vertices))
        o.evaluated_get(dg).to_mesh_clear()
    return FIGURE_HEIGHT / top


def game(v, scale):
    return Vector((-v.x, v.z, -v.y)) * scale


def weights_on(o, bones):
    """Vertex i's weights as a list of (index in bones, weight) from o's groups named for those bones, normalised."""
    names = {g.index: g.name for g in o.vertex_groups}
    out = []
    for v in o.data.vertices:
        ws = {}
        for e in v.groups:
            n = names[e.group]
            n = bones.get(n)
            if n is not None and e.weight > WEIGHT_LEAST:
                ws[n] = ws.get(n, 0.0) + e.weight
        total = sum(ws.values())
        if total <= 0.0:
            raise SystemExit('%s: vertex %d has no weight on its rig\'s bones (%s). On the floppy ears, '
                             'anim_scripts/fit_floppy_ears.py gives them some.' % (o.name, v.index, ', '.join(bones)))
        out.append([(b, w / total) for b, w in sorted(ws.items())])
    return out


def mesh_lines(o, scale, f):
    """The vertices and triangles, in the game's space (base shape, the rig at rest), the winding reversed as the garments'."""
    for v in o.data.vertices:
        f.write('v %.5f %.5f %.5f\n' % tuple(game(o.matrix_world @ v.co, scale)))
    o.data.calc_loop_triangles()
    for t in o.data.loop_triangles:
        a, b, c = t.vertices
        f.write('f %d %d %d\n' % (a, c, b))


def ear_chain(rig, side):
    """An ear's bones from the root: Ear.L, Ear.L.001, ... as far as they go, as an ear may have any number."""
    chain = [rig.data.bones['Ear.%s' % side]]
    while 'Ear.%s.%03d' % (side, len(chain)) in rig.data.bones:
        chain.append(rig.data.bones['Ear.%s.%03d' % (side, len(chain))])
    return chain


def write_ears(path, scale, mesh, rig_name):
    o, rig = animal_parts.find(bpy.data.objects, mesh), animal_parts.find(bpy.data.objects, rig_name)
    if o is None or rig is None:
        print('CAT no ears (%s on %s)' % (mesh, rig_name))
        return
    bones, joints = {}, {}
    for side in ('L', 'R'):
        chain = ear_chain(rig, side)
        for k, b in enumerate(chain):
            bones[b.name] = (side, k)
        joints[side] = [rig.matrix_world @ b.head_local for b in chain] + [rig.matrix_world @ chain[-1].tail_local]
    ws = weights_on(o, bones)
    for v, w in zip(o.data.vertices, ws):
        side = 'L' if (o.matrix_world @ v.co).x > 0.0 else 'R'   # Blender's left is +x
        if any(who[0] != side for who, _ in w):
            raise SystemExit('%s: vertex %d is on the %s side but weighted to the other ear\'s bones, which would swing it '
                             'about that ear\'s joints. anim_scripts/tidy_cat_parts.py moves them.' % (mesh, v.index, side))
    inner = o.vertex_groups.get(LINING_GROUP)
    lined = [v.index for v in o.data.vertices if inner and any(e.group == inner.index and e.weight > 0.5 for e in v.groups)]
    with open(path, 'w') as f:
        f.write('# M3AT: ears, from the rig\'s %s (anim_scripts/export_cat.py).\n' % o.name)
        if o.get('m3at_plain'):
            f.write('plain\n')      # bare skin: no strand grain or fluff (other mods' gene ears, make_gene_parts.py)
        mesh_lines(o, scale, f)
        for side in ('L', 'R'):
            for k, p in enumerate(joints[side]):
                f.write('ear %s %d %.5f %.5f %.5f\n' % ((side, k) + tuple(game(p, scale))))
        for i, w in enumerate(ws):
            f.write('ew %d %s\n' % (i, ' '.join('%s %d %.5f' % (who[0], who[1], x) for who, x in w)))
        for k in range(0, len(lined), 32):
            f.write('inner %s\n' % ' '.join(str(i) for i in lined[k:k + 32]))
        keys = key_lines(o, scale, f)
    print('CAT %s: %d vertices, %d triangles, %d in the lining%s' % (mesh, len(o.data.vertices), len(o.data.polygons), len(lined),
                                                                   ', keys ' + ', '.join(keys) if keys else ''))


def key_lines(o, scale, f):
    """Each shape key but the basis as `key <name>` and a `d i x y z` line per vertex it moves (game space, cells)."""
    if o.data.shape_keys is None:
        return []
    ref = o.data.shape_keys.reference_key
    names = []
    for kb in o.data.shape_keys.key_blocks:
        if kb == ref:
            continue
        f.write('key %s\n' % kb.name)
        for i, v in enumerate(o.data.vertices):
            d = game(o.matrix_world @ kb.data[i].co, scale) - game(o.matrix_world @ v.co, scale)
            if d.length > 1e-6:
                f.write('d %d %.5f %.5f %.5f\n' % ((i,) + tuple(d)))
        names.append(kb.name)
    return names


def tail_rig_of(o, rig):
    """The tail's joints in world space, from the root, and each vertex's weights on them."""
    chain = [b for b in rig.data.bones if b.name != TAIL_END]
    chain.sort(key=lambda b: len(b.parent_recursive))
    bones = {b.name: k for k, b in enumerate(chain)}
    if TAIL_END in rig.data.bones:
        bones[TAIL_END] = len(chain) - 1
    end = rig.data.bones.get(TAIL_END) or chain[-1]
    return [rig.matrix_world @ b.head_local for b in chain] + [rig.matrix_world @ end.tail_local], weights_on(o, bones)


def fur_tail_parts(scale):
    """The furry tail made from the smooth one (fur_tail.py), with the rig at rest: vertices, triangles, joints, weights."""
    o, rig = animal_parts.find(bpy.data.objects, TAIL), animal_parts.find(bpy.data.objects, TAIL_RIG)
    joints, ws = tail_rig_of(o, rig)
    return fur_tail.build(o, joints, ws, scale)


def write_fur_tail(path, scale):
    if animal_parts.find(bpy.data.objects, TAIL) is None or animal_parts.find(bpy.data.objects, TAIL_RIG) is None:
        return
    verts, tris, joints, ws = fur_tail_parts(scale)
    with open(path, 'w') as f:
        f.write('# M3AT: the furry tail, made from the rig\'s %s (anim_scripts/fur_tail.py).\n' % TAIL)
        for v in verts:
            f.write('v %.5f %.5f %.5f\n' % tuple(game(v, scale)))
        for a, b, c in tris:
            f.write('f %d %d %d\n' % (a, c, b))
        for k, p in enumerate(joints):
            f.write('tail %d %.5f %.5f %.5f\n' % ((k,) + tuple(game(p, scale))))
        for i, w in enumerate(ws):
            f.write('tw %d %s\n' % (i, ' '.join('%d %.5f' % bw for bw in w)))


def write_tail(path, scale, mesh=TAIL, rig_name=TAIL_RIG):
    o, rig = animal_parts.find(bpy.data.objects, mesh), animal_parts.find(bpy.data.objects, rig_name)
    if o is None or rig is None:
        print('CAT no tail (%s on %s)' % (mesh, rig_name))
        return
    joints, ws = tail_rig_of(o, rig)
    chain = joints[:-1]
    inner = o.vertex_groups.get(LINING_GROUP)
    tip = [v.index for v in o.data.vertices if inner and any(e.group == inner.index and e.weight > 0.5 for e in v.groups)]
    with open(path, 'w') as f:
        f.write('# M3AT: a tail or wing, from the rig\'s %s (anim_scripts/export_cat.py).\n' % o.name)
        # A race part's: the bone it rides when not the hips (its rig's parent bone), its side swing turned round, no grain.
        if rig.parent_type == 'BONE' and rig.parent_bone and rig.parent_bone != 'spine':
            f.write('bone %s\n' % rig.parent_bone)
        if o.get('m3at_mirror', 1) < 0:
            f.write('mirror -1\n')
        if o.get('m3at_plain', False):
            f.write('plain\n')
        if o.get('m3at_texture') and o.data.uv_layers:
            f.write('texture %s\n' % animal_parts.current_file(o['m3at_texture']))   # an image of its own (the snake's scales), by these places
        mesh_lines(o, scale, f)
        if o.get('m3at_texture') and o.data.uv_layers:
            uv, at = o.data.uv_layers.active, {}
            for loop in o.data.loops:
                at.setdefault(loop.vertex_index, tuple(uv.data[loop.index].uv))
            for i in range(len(o.data.vertices)):
                f.write('t %.5f %.5f\n' % at.get(i, (0.0, 0.0)))
        for k, p in enumerate(joints):
            f.write('tail %d %.5f %.5f %.5f\n' % ((k,) + tuple(game(p, scale))))
        for i, w in enumerate(ws):
            f.write('tw %d %s\n' % (i, ' '.join('%d %.5f' % bw for bw in w)))
        for k in range(0, len(tip), 32):
            f.write('inner %s\n' % ' '.join(str(i) for i in tip[k:k + 32]))
    print('CAT %s: %d vertices, %d triangles, %d bones' % (mesh, len(o.data.vertices), len(o.data.polygons), len(chain)))


def file_of(o):
    """The game file a mesh is written to: m3at_file, else (a rig not yet tidied by tidy_animal_parts.py) the old
    properties or animal_parts.py's list by its old name."""
    if o.type != 'MESH':
        return None
    file = o.get('m3at_file') or o.get('m3at_race_file') or o.get('m3at_horns_file')
    if file:
        return animal_parts.current_file(file)   # (an old name would bring the old file back)
    p = next((p for p in animal_parts.PARTS if o.name in (p[0], p[3])), None)
    return p[2] if p else None


def animal_meshes():
    """Every animal part in the .blend with its file: ears, tails and wings (on an armature of their own) and horns."""
    return [(o, f) for o in bpy.data.objects for f in [file_of(o)] if f]


def is_horns(o):
    """Horns are a mesh with a horn.N group per horn, on the metarig's head bone (no rig of their own)."""
    return any(g.name.startswith('horn.') for g in o.vertex_groups)


def write_animal_parts(out, scale):
    """Each ear, tail and wing mesh (on its own rig): ears where the rig has Ear.L, else a tail (a wing is one on
    another bone)."""
    for o, file in animal_meshes():
        rig = o.parent
        if is_horns(o) or rig is None or rig.type != 'ARMATURE':
            continue
        if 'Ear.L' in rig.data.bones:
            write_ears(os.path.join(out, file), scale, o.name, rig.name)
        else:
            write_tail(os.path.join(out, file), scale, o.name, rig.name)


def write_horns(out, scale):
    """The horns in the rig (a mesh on the head bone with horn.N groups, no rig), in make_horns.py's form: each horn's
    vertices (its horn.N group) together, its root on the skin (its root group's middle and m3at_root_offsets), the root
    group darker, and the shape keys as key/d lines ("horns_<name>.txt#<key>" in the game)."""
    for o, file in animal_meshes():
        if not is_horns(o):
            continue
        groups = {g.index: g.name for g in o.vertex_groups}
        horns = sorted((int(n.split('.')[1]), i) for i, n in groups.items() if n.startswith('horn.'))
        root_group = next((i for i, n in groups.items() if n == 'root'), None)
        horn_of, rooted = {}, set()
        for v in o.data.vertices:
            for e in v.groups:
                if e.weight > 0.5 and groups[e.group].startswith('horn.'):
                    horn_of.setdefault(v.index, int(groups[e.group].split('.')[1]))
                if e.group == root_group and e.weight > 0.5:
                    rooted.add(v.index)
        missing = [v.index for v in o.data.vertices if v.index not in horn_of]
        if missing:
            raise SystemExit('%s: vertex %d is in no horn.N group' % (o.name, missing[0]))
        order = [i for k, _ in horns for i in sorted(v for v, h in horn_of.items() if h == k)]
        new = {old: n for n, old in enumerate(order)}
        place = [game(o.matrix_world @ o.data.vertices[i].co, scale) for i in order]
        offsets = list(o.get('m3at_root_offsets', []))
        o.data.calc_loop_triangles()
        with open(os.path.join(out, file), 'w') as f:
            f.write('# M3AT: %s, from the rig\'s %s (anim_scripts/export_cat.py).\n' % (file, o.name))
            for p in place:
                f.write('v %.5f %.5f %.5f\n' % tuple(p))
            for t in o.data.loop_triangles:
                a, b, c = (new[i] for i in t.vertices)
                f.write('f %d %d %d\n' % (a, c, b))
            first, lines = 0, []
            for k, _ in horns:
                mine = [i for i in order if horn_of[i] == k]
                ring = [new[i] for i in mine if i in rooted] or [new[i] for i in mine]
                mid = sum((place[i] for i in ring), Vector()) / len(ring)
                off = Vector(offsets[3 * k:3 * k + 3]) if len(offsets) >= 3 * k + 3 else Vector()
                lines.append('horn %.5f %.5f %.5f %d %d\n' % (tuple(mid + off) + (first, len(mine))))
                first += len(mine)
            f.writelines(lines)
            f.write('root %s\n' % ' '.join(str(new[i]) for i in sorted(rooted)))
            keys = o.data.shape_keys
            for kb in (keys.key_blocks if keys else []):
                if kb == keys.reference_key:
                    continue
                f.write('key %s\n' % kb.name)
                for i in order:
                    d = game(o.matrix_world @ kb.data[i].co, scale) - game(o.matrix_world @ o.data.vertices[i].co, scale)
                    if d.length > 1e-6:
                        f.write('d %d %.5f %.5f %.5f\n' % ((new[i],) + tuple(d)))
        print('CAT %s: %d vertices, %d horns%s' % (o.name, len(order), len(horns), ', keys ' + ', '.join(
            kb.name for kb in keys.key_blocks if kb != keys.reference_key) if keys else ''))


def write(out, scale=None):
    """Writes the ears' files and tail_cat.txt into out, with the rig at rest meanwhile (the .blend is never saved by a batch run)."""
    if scale is None:
        scale = figure_scale()
    rigs = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    was = {o: o.data.pose_position for o in rigs}
    for o in rigs:
        o.data.pose_position = 'REST'
    # Parts are kept hidden in the rig, and Blender may leave a hidden object's place out of date: shown meanwhile.
    hidden = [o for o in bpy.context.view_layer.objects if o.hide_get()]
    parts = {o for o, _ in animal_meshes()}
    hidden = [o for o in hidden if o in parts or any(m.parent == o for m in parts)]
    for o in hidden:
        o.hide_set(False)
    bpy.context.view_layer.update()
    try:
        # A rig without Furry_Tail (one not yet tidied, the v2 body's): make_fluffy_tail.py's file is left alone, and
        # without that either the furry tail is made from the cat tail (fur_tail.py).
        fluffy = os.path.join(out, 'tail_furry.txt')
        if bpy.data.objects.get('Furry_Tail') is None and not os.path.exists(fluffy):
            write_fur_tail(fluffy, scale)
        write_animal_parts(out, scale)
        write_horns(out, scale)
    finally:
        for o, p in was.items():
            o.data.pose_position = p
        for o in hidden:
            o.hide_set(True)
        bpy.context.view_layer.update()


if __name__ == '__main__':
    write(sys.argv[sys.argv.index('--') + 1])
