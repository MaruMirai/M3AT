"""Mends bone weights after Symmetrize: copies one half's weights onto the other, with .L and .R swapped.

Symmetrize (unless "Mirror Vertex Groups" is ticked) copies each vertex's weights to its mirror under the same group
names, so the new half ends up weighted to the old half's bones: on v2body.blend (2026-11-28) the whole +x half was
weighted to thigh.R, upper_arm.R and so on, and the .R bones moved both legs. This gives every vertex on the replaced
half its mirror's weights, with each side name flipped (thigh.R -> thigh.L, hand.R.001 -> hand.L.001, also _L/_R);
groups without a side (spine, the dashed garment groups) are copied as they are. A vertex on the middle line keeps
its weights, with each .L/.R pair set to their mean so it is exactly symmetric.

In Blender: open it in the Text Editor and press Run Script once. That adds "Mirror Weights (auto)", "from -x" and
"from +x" to the dropdown menu under the Vertex Groups list, which mend the active mesh, in Object, Edit or Weight
Paint Mode, with undo. Nothing is saved. "auto" keeps the half whose side names agree with the armature it is bound
to (the half where thigh.L's weights sit is the half where the thigh.L bone is), which after a plain Symmetrize is
the half that was painted. Headless, it mends each mesh named (default: Body) and saves to out.blend, never over the
file it opened unless out is that file:

    blender -b <in.blend> --python anim_scripts/mirror_weights.py -- auto|-x|+x <out.blend> [mesh ...]

The halves are by the sign of x in the mesh's own space. The mesh must be symmetric (each vertex's mirror within
SAME of another vertex); a vertex with no mirror is left alone and counted. A side group missing on the mesh (say
foot.L when only foot.R was ever painted) is made.
"""
import re
import sys

import bpy
from mathutils import kdtree

SAME = 1e-4   # a vertex this close to another's mirror is its mirror; also the middle line's width
SIDE = re.compile(r'(?<=[._])([LRlr])(?=$|[._])')


def flip(name):
    """The group name for the other side, or the same name if it has no side."""
    return SIDE.sub(lambda m: {'L': 'R', 'R': 'L', 'l': 'r', 'r': 'l'}[m.group(1)], name)


def side_of(name):
    m = SIDE.search(name)
    return m.group(1).upper() if m else None


def guess_keep(o):
    """'+x' or '-x': the half whose side-named weights match the bones' sides in the mesh's armature, or None."""
    arm = next((m.object for m in o.modifiers if m.type == 'ARMATURE' and m.object), None) or (
        o.parent if o.parent and o.parent.type == 'ARMATURE' else None)
    if arm is None:
        return None
    to_mesh = o.matrix_world.inverted() @ arm.matrix_world
    bone_x = {}   # which sign of x (in the mesh's space) each side-named bone lies on
    for b in arm.data.bones:
        x = (to_mesh @ ((b.head_local + b.tail_local) / 2)).x
        if side_of(b.name) and abs(x) > SAME:
            bone_x[b.name] = 1 if x > 0 else -1
    names = [g.name for g in o.vertex_groups]
    score = {1: 0.0, -1: 0.0}   # per half: weight on bones of its own side minus weight on bones of the other's
    for v in o.data.vertices:
        if abs(v.co.x) <= SAME:
            continue
        half = 1 if v.co.x > 0 else -1
        for g in v.groups:
            bx = bone_x.get(names[g.group])
            if bx is not None:
                score[half] += g.weight if bx == half else -g.weight
    if score[1] == score[-1]:
        return None
    return '+x' if score[1] > score[-1] else '-x'


def mirror_weights(o, keep):
    """Mirrors every vertex group of mesh object o from the keep half ('+x' or '-x'); o must be in Object Mode.
    Returns (vertices rewritten, vertices with no mirror)."""
    sign = 1 if keep == '+x' else -1
    me = o.data
    vg = o.vertex_groups
    names = [g.name for g in vg]
    kd = kdtree.KDTree(len(me.vertices))
    for v in me.vertices:
        kd.insert(v.co, v.index)
    kd.balance()
    new = {}   # vertex index -> {group name: weight}
    lone = 0
    for v in me.vertices:
        if abs(v.co.x) <= SAME:
            w = {names[g.group]: g.weight for g in v.groups}
            new[v.index] = {k: (x + w.get(flip(k), 0.0)) / 2 if flip(k) != k else x for k, x in w.items()}
            # A side group only one half of the pair is in gets the other at the same mean.
            for k, x in list(new[v.index].items()):
                new[v.index].setdefault(flip(k), x)
        elif v.co.x * -sign > SAME:   # on the half being replaced
            co, j, d = kd.find((-v.co.x, v.co.y, v.co.z))
            if d < SAME:
                new[v.index] = {flip(names[g.group]): g.weight for g in me.vertices[j].groups}
            else:
                lone += 1
    for i, w in new.items():
        for g in me.vertices[i].groups[:]:
            vg[g.group].remove([i])
        for k, x in w.items():
            g = vg.get(k) or vg.new(name=k)
            g.add([i], x, 'REPLACE')
    me.update()
    return len(new), lone


class MARU_OT_mirror_weights(bpy.types.Operator):
    """Copy one half's bone weights onto the other half with .L and .R swapped (mends weights after Symmetrize)"""
    bl_idname = 'object.maru_mirror_weights'
    bl_label = 'Mirror Weights'
    bl_options = {'REGISTER', 'UNDO'}

    keep: bpy.props.EnumProperty(name='Keep', items=(
        ('auto', 'auto', 'Keep the half whose side names agree with the armature'),
        ('-x', '-x', 'Keep the -x half'), ('+x', '+x', 'Keep the +x half')))

    @classmethod
    def poll(cls, context):
        o = context.object
        return o is not None and o.type == 'MESH' and len(o.vertex_groups) > 0

    def execute(self, context):
        o = context.object
        keep = self.keep
        if keep == 'auto':
            keep = guess_keep(o)
            if keep is None:
                self.report({'ERROR'}, 'Could not tell which half is right: no armature, or both halves agree '
                                       'with it equally (already mirrored?); use "from -x" or "from +x"')
                return {'CANCELLED'}
        # Edit Mode keeps the mesh (and its weights) in its own copy, which would overwrite what is written here.
        was = o.mode
        if was != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        done, lone = mirror_weights(o, keep)
        if was != 'OBJECT':
            bpy.ops.object.mode_set(mode=was)
        self.report({'WARNING'} if lone else {'INFO'}, 'Mirrored weights onto %d vertices from the %s half%s' % (
            done, keep, ', %d with no mirror left alone' % lone if lone else ''))
        return {'FINISHED'}


def menu(self, context):
    self.layout.separator()
    for keep, text in (('auto', 'Mirror Weights (auto)'), ('-x', 'Mirror Weights from -x'),
                       ('+x', 'Mirror Weights from +x')):
        self.layout.operator(MARU_OT_mirror_weights.bl_idname, text=text).keep = keep


if '--' in sys.argv:
    args = sys.argv[sys.argv.index('--')+1:]
    keep_arg, out = args[:2]
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for name in args[2:] or ['Body']:
        o = bpy.data.objects.get(name)
        if o is None or o.type != 'MESH':
            print('mirror_weights: no mesh %s' % name)
            continue
        keep = guess_keep(o) if keep_arg == 'auto' else keep_arg
        if keep is None:
            print('mirror_weights: %s, could not tell which half is right (no armature, or already mirrored); give -x or +x' % name)
            continue
        done, lone = mirror_weights(o, keep)
        print('mirror_weights: %s, %d vertices from the %s half%s' % (
            name, done, keep, ', %d with no mirror left alone' % lone if lone else ''))
    bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
else:
    # Run again from the Text Editor, it replaces the menu entries rather than adding a second set.
    old = getattr(bpy.types, 'OBJECT_OT_maru_mirror_weights', None)
    if old is not None:
        bpy.utils.unregister_class(old)
    old = bpy.app.driver_namespace.get('maru_mirror_weights_menu')
    if old is not None:
        bpy.types.MESH_MT_vertex_group_context_menu.remove(old)
    bpy.utils.register_class(MARU_OT_mirror_weights)
    bpy.types.MESH_MT_vertex_group_context_menu.append(menu)
    bpy.app.driver_namespace['maru_mirror_weights_menu'] = menu
