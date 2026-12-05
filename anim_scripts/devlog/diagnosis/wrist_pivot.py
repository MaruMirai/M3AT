"""Test copy: the wrist ring rolls about its own centre. fore_twist and wrist_half moved sideways by the wrist ring centre's
offset from the elbow-wrist line, fore_twist aimed at a new non-rolling target (child of fore_line) at the wrist plus that
offset.   blender -b <file> --python wrist_pivot.py -- <out> [share of the offset, 1]"""
import bpy, sys, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; out = a[0]; share = float(a[1]) if len(a) > 1 else 1.0
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; me = body.data
g = {x.name: x.index for x in body.vertex_groups}
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT'); eb = rig.data.edit_bones
for s in 'LR':
    gi = g['wrist_half.' + s]
    toarm = rig.matrix_world.inverted() @ body.matrix_world
    ring = [toarm @ v.co for v in me.vertices if any(e.group == gi and e.weight > 0.99 for e in v.groups)]
    c = sum(ring, Vector()) / len(ring)
    e, h = eb['forearm.' + s].head.copy(), eb['hand.' + s].head.copy(); d = (h - e).normalized()
    off = (c - e) - d * (c - e).dot(d); off *= share
    for n in ('fore_twist.' + s, 'wrist_half.' + s):
        b = eb[n]; roll = b.roll; b.use_connect = False; b.head += off; b.tail += off; b.roll = roll
    t = eb.new('wrist_aim.' + s); t.head = h + off; t.tail = h + off + d * 0.2; t.parent = eb['fore_line.' + s]; t.use_deform = False
    print('MOVED', s, 'offset', round(off.length, 3), 'ring', len(ring))
bpy.ops.object.mode_set(mode='OBJECT')
for s in 'LR':
    for c in rig.pose.bones['fore_twist.' + s].constraints:
        if c.type == 'DAMPED_TRACK': c.subtarget = 'wrist_aim.' + s
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED', out)
