"""Blender: tries weightings of the Body against squashing at the joints. For each variant the Body's bone weights are set
(in memory, never saved), the rig posed in POSES, and the posed Body dumped; prints the body's volume in each pose
against rest, per variant. Writes <out>_<variant>.npz (as pose_test.py's, for posecmp-style pictures).
  blender -b file.blend --python weights_test.py -- <out prefix> [variant ...]
Variants (a dq prefix: dual-quaternion skinning, Blender's Preserve Volume): given (as the file has them), heat (Blender's automatic weights), smooth (given, smoothed along the mesh
SMOOTH_REPEAT times by SMOOTH_FACTOR, then normalised), heatsmooth."""
import bpy, sys, math, numpy as np
from mathutils import Quaternion, Vector

argv = sys.argv[sys.argv.index('--') + 1:]
out = argv[0]; variants = argv[1:] or ['given', 'heat', 'smooth']
SMOOTH_FACTOR, SMOOTH_REPEAT = 0.5, 4
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']
rig.data.pose_position = 'POSE'
if rig.animation_data: rig.animation_data.action = None
deform = [b.name for b in rig.data.bones if b.use_deform]
given = {}
for g in body.vertex_groups:
    if g.name in deform:
        given[g.name] = [(v.index, x.weight) for v in body.data.vertices for x in v.groups if x.group == g.index]

def set_given():
    for n in deform:
        g = body.vertex_groups.get(n)
        if g: body.vertex_groups.remove(g)
    for n, vw in given.items():
        g = body.vertex_groups.new(name=n)
        for i, w in vw: g.add([i], w, 'REPLACE')

def select_only(*objs):
    for o in bpy.context.view_layer.objects: o.select_set(False)
    for o in objs: o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = objs[-1]

def set_heat():
    for n in deform:
        g = body.vertex_groups.get(n)
        if g: body.vertex_groups.remove(g)
    keep = [(m.name, m.object) for m in body.modifiers if m.type == 'ARMATURE']
    select_only(body, rig)
    bpy.ops.object.parent_set(type='ARMATURE_AUTO', keep_transform=True)
    # parent_set adds its own Armature modifier: keep one
    arms = [m for m in body.modifiers if m.type == 'ARMATURE']
    for m in arms[1:]: body.modifiers.remove(m)
    # the hands' and the face's groups the heat leaves odd are not looked at here

def smooth():
    select_only(body)
    bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
    bpy.ops.object.vertex_group_smooth(group_select_mode='BONE_DEFORM', factor=SMOOTH_FACTOR, repeat=SMOOTH_REPEAT)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode='BONE_DEFORM', lock_active=False)
    bpy.ops.object.mode_set(mode='OBJECT')

def rot(bone, axis, deg):
    pb = rig.pose.bones[bone]; pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = Quaternion(Vector(axis), math.radians(deg)) @ pb.rotation_quaternion
def both(b, axis, deg):
    rot(b + '.L', axis, deg); rot(b + '.R', (axis[0], -axis[1], -axis[2]), deg)
POSES = {
    'rest': [],
    'armdown': [('upper_arm', (0, 0, 1), -45)],
    'armup': [('upper_arm', (0, 0, 1), 70)],
    'armfwd': [('upper_arm', (1, 0, 0), 80)],
    'elbow': [('forearm', (1, 0, 0), 100)],
    'hip': [('thigh', (1, 0, 0), -90)],
    'sit': [('thigh', (1, 0, 0), -95), ('shin', (1, 0, 0), 100)],
    'kneel': [('shin', (1, 0, 0), 130)],
}
def volume(V, T):
    return abs(np.einsum('ij,ij->i', V[T[:, 0]], np.cross(V[T[:, 1]], V[T[:, 2]])).sum()) / 6

for var in variants:
    set_given()
    if 'heat' in var: set_heat()
    if var.endswith('smooth'): smooth()
    for m in body.modifiers:
        if m.type == 'ARMATURE': m.use_deform_preserve_volume = var.startswith('dq')
    res = {}; vols = {}
    for name, moves in POSES.items():
        for pb in rig.pose.bones:
            pb.rotation_mode = 'QUATERNION'; pb.rotation_quaternion = Quaternion()
        for b, ax, deg in moves: both(b, ax, deg)
        bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
        ev = body.evaluated_get(dg); me = ev.to_mesh(); me.calc_loop_triangles()
        V = np.array([tuple(body.matrix_world @ v.co) for v in me.vertices]); T = np.array([tuple(t.vertices) for t in me.loop_triangles])
        ev.to_mesh_clear()
        res[name + '_BV'] = V; res[name + '_BT'] = T
        res[name + '_J'] = np.array([tuple(rig.matrix_world @ pb.head) for pb in rig.pose.bones])
        vols[name] = volume(V, T)
    res['bones'] = np.array([pb.name for pb in rig.pose.bones])
    np.savez('%s_%s.npz' % (out, var), **res)
    print('VOL %-10s ' % var + '  '.join('%s %+.1f%%' % (k, 100 * (v / vols['rest'] - 1)) for k, v in vols.items() if k != 'rest'))
