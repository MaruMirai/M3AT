"""Blender: adds the driven elbow helper bones to a two-ring fan body (build_bentrest.py's output, rest 0), both sides.
  blender -b <in.blend> --python anim_scripts/joint_lab/add_crease_bones.py -- <out.blend> <crease_best.npz>
elbow_half.X (deforms: the two rings' backs): at the elbow, a child of the upper arm, turned half as far as the forearm
(Copy Rotation at 0.5; it rests the way the forearm does, so straight is no turn).
elbow_crease.X (deforms: the shared crease pair): a child of elbow_half, pushed along its own z (the inner side, which
the half turn carries onto the bend's diagonal) by push_gain * min(r (1/cos(b/2) - 1), cap r), where r is the crease's
distance from the pivot: where two full-thickness limbs meet.
elbow_ref.X (no deform): the wrist's place were the forearm straight. Its distance from the real wrist is
2 L sin(b/2) (L the forearm's length), which gives the bend b free of the forearm's roll.
push_gain and push_cap are custom properties on the rig object, to try by hand. Never saves over its input."""
import bpy, sys, numpy as np
from mathutils import Vector, kdtree
argv = sys.argv[sys.argv.index('--') + 1:]
out, f = argv[0], np.load(argv[1])
assert bpy.path.abspath(out) != bpy.data.filepath, 'never over the file it opened'
body = bpy.data.objects['Body']; rig = bpy.data.objects['metarig']; me = body.data
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
CREASE = [294, 301]; BACKS = [295, 296, 297, 298, 299, 300, 443, 444, 445, 446, 447, 448]
toW = body.matrix_world
kd = kdtree.KDTree(len(me.vertices))
for v in me.vertices: kd.insert(toW @ v.co, v.index)
kd.balance()
def at(i, side):   # by place, as the weld renumbered the vertices
    p = Vector(f['V'][i])
    if side == 'R': p.x = -p.x
    co, k, dist = kd.find(p); assert dist < 1e-4, (i, side, dist); return k
VERTS = {s: ([at(i, s) for i in CREASE], [at(i, s) for i in BACKS]) for s in 'LR'}
assert all(len(set(a)) == 2 and len(set(b)) == 12 for a, b in VERTS.values())

bpy.context.view_layer.objects.active = rig; rig.hide_set(False); rig.select_set(True)
mirror = rig.data.use_mirror_x; rig.data.use_mirror_x = False
bpy.ops.object.mode_set(mode='EDIT')
eb = rig.data.edit_bones; length = {}
for s in 'LR':
    flip = Vector((1, 1, 1)) if s == 'L' else Vector((-1, 1, 1))
    n, inner = Vector(f['n']) * flip, Vector(f['inner']) * flip
    fo, up = eb['forearm.' + s], eb['upper_arm.' + s]
    length[s] = fo.length
    h = eb.new('elbow_half.' + s); h.head = fo.head; h.tail = fo.head + (fo.tail - fo.head) * 0.2; h.roll = fo.roll
    h.parent = up; h.use_connect = False; h.use_deform = True
    c = eb.new('elbow_crease.' + s); c.head = fo.head; c.tail = fo.head + n * 0.4; c.align_roll(inner)
    c.parent = h; c.use_connect = False; c.use_deform = True
    r = eb.new('elbow_ref.' + s); r.head = fo.tail; r.tail = fo.tail + (fo.tail - fo.head) * 0.1
    r.parent = up; r.use_connect = False; r.use_deform = False
bpy.ops.object.mode_set(mode='OBJECT'); rig.data.use_mirror_x = mirror

rig['push_gain'] = 1.0; rig['push_cap'] = float(f['cap'])
for k, top in (('push_gain', 2.0), ('push_cap', 20.0)):
    rig.id_properties_ui(k).update(min=0.0, max=top)
for s in 'LR':
    con = rig.pose.bones['elbow_half.' + s].constraints.new('COPY_ROTATION')
    con.target = rig; con.subtarget = 'forearm.' + s; con.influence = 0.5
    con.target_space = con.owner_space = 'POSE'
    d = rig.pose.bones['elbow_crease.' + s].driver_add('location', 2).driver
    d.type = 'SCRIPTED'
    v = d.variables.new(); v.name = 'd'; v.type = 'LOC_DIFF'
    for t, b in zip(v.targets, ('forearm_end', 'elbow_ref.' + s)):
        t.id = rig; t.bone_target = ('hand.' + s) if b == 'forearm_end' else b
    for name in ('push_gain', 'push_cap'):
        v = d.variables.new(); v.name = name[5:]; v.type = 'SINGLE_PROP'
        v.targets[0].id = rig; v.targets[0].data_path = '["%s"]' % name
    r = float(f['r'])
    d.expression = 'gain*%.4f*min(1/sqrt(max(1-d*d/%.4f,0.0025))-1,cap)' % (r, (2 * length[s]) ** 2)

deform = {b.name for b in rig.data.bones if b.use_deform}
for s in 'LR':
    for name, ids in zip(('elbow_crease.' + s, 'elbow_half.' + s), VERTS[s]):
        g = body.vertex_groups.get(name) or body.vertex_groups.new(name=name)
        for i in ids:
            for e in list(me.vertices[i].groups):
                vg = body.vertex_groups[e.group]
                if vg.name in deform and vg.name != name: vg.remove([i])
            g.add([i], 1.0, 'REPLACE')
bpy.context.view_layer.update()
print('ADDED r %.3f, forearm %.3f:' % (float(f['r']), length['L']), rig.pose.bones['elbow_crease.L'].id_data.animation_data.drivers[0].driver.expression)
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
