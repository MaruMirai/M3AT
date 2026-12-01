"""Adds thumb bones (thumb.X, thumb.X.001, as the game rig has: Models/pawnHumanRig.blend) to a v2 body's rig, which
lacks them though the Body has thumb weights and the clips turn the thumbs. Placed on the v2 hand's own thumb:
thumb.X from the middle of its root (the hole it grows from, 311 318 439 440 441 on the left) to the middle of its joint
ring (346 347 349 350), thumb.X.001 from there to its tip (356); the right side the left's mirror.
  blender -b <in.blend> --python add_thumbs.py -- <out.blend>"""
import bpy, sys
from mathutils import Vector
out = sys.argv[sys.argv.index('--') + 1]
body = bpy.data.objects['Body']; rig = bpy.data.objects['metarig']
mw = body.matrix_world; inv = rig.matrix_world.inverted()
P = lambda ids: inv @ (mw @ (sum((body.data.vertices[i].co for i in ids), Vector()) / len(ids)))
root, joint, tip = P([311, 318, 439, 440, 441]), P([346, 347, 349, 350]), P([356])
bpy.context.view_layer.objects.active = rig
for o in bpy.context.selected_objects: o.select_set(False)
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
eb = rig.data.edit_bones
for side, m in (('L', 1), ('R', -1)):
    if 'thumb.' + side in eb: continue
    f = lambda v: Vector((v.x * m, v.y, v.z))
    hand = eb['hand.' + side]
    a = eb.new('thumb.' + side); a.head = f(root); a.tail = f(joint); a.parent = hand; a.use_deform = True
    b = eb.new('thumb.%s.001' % side); b.head = f(joint); b.tail = f(tip); b.parent = a; b.use_connect = True; b.use_deform = True
    for e in (a, b):   # roll so the bone's z points up the hand's back, as near as can be
        e.align_roll(hand.z_axis)
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=out)
print('THUMBS ADDED', root, joint, tip)
