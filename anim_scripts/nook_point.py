"""Measures the nook of the body's right hand with the thumb opened as weapon clips open it (walk.THUMB_OPEN): the skin
in the web between the thumb and the index finger, as seen from the fist (the HandGrip point along the hand bone), for
holding a weapon's handle in it (Source/WeaponAnchors.cs, NookPointR; anim_scripts/preview.py, NOOK_POINT). Run it again
when the hand mesh or THUMB_OPEN changes and copy the numbers into both (the game's are the armature's (x, y, z) as
(-x, z, -y), as palm_point.py's).

    /home/t/Programs/blender-5.2.3-linux-x64/blender -b Models/v2body.blend --python anim_scripts/nook_point.py [-- out.png]

The way to the nook: from the fist toward the middle of the thumb's root and the index finger's knuckle (the hand's
first finger joint, on the thumb's side of the hand), square to the palm's facing (palm_point.py's), so it lies in the
palm's plane. The nook is where a ray from the fist that way leaves the skin (the fist is inside the hand). Given an
out.png, renders the hand with the fist (blue) and the nook (red)."""
import os, sys
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import walk

FIGURE_HEIGHT = 1.25
PALM_FACING = Vector((-0.0568, -0.2534, -0.9657))   # preview.py's PALM_FACING (armature space, right hand at rest)

arm = walk.arm
body = bpy.data.objects['Body']
walk.set_gait(0.0)
X = walk.stand_pose()
walk.HANDS_HELD = True   # the thumbs opened as a weapon clip opens them
walk.apply_pose(X)
walk.HANDS_HELD = False
bpy.context.view_layer.update()
top = None
for part in walk.body_parts():
    ev = part.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    part_top = max((part.matrix_world @ v.co).z for v in me.vertices)
    top = part_top if top is None else max(top, part_top)
    ev.to_mesh_clear()
scale = FIGURE_HEIGHT / top   # model units per Blender unit

# everything in the hand bone's rest frame (armature space as it is at rest), the posed mesh brought back through the
# hand's pose
pb = arm.pose.bones['hand.R']
back = arm.data.bones['hand.R'].matrix_local @ pb.matrix.inverted() @ arm.matrix_world.inverted()
dg = bpy.context.evaluated_depsgraph_get()
ev = body.evaluated_get(dg)
me = ev.to_mesh()
verts = [back @ (body.matrix_world @ v.co) for v in me.vertices]
tree = BVHTree.FromPolygons(verts, [tuple(p.vertices) for p in me.polygons])
ev.to_mesh_clear()

bone = arm.data.bones['hand.R']
head, tail = bone.head_local, bone.tail_local
d0 = (tail - head).normalized()
fist = head + d0 * walk.HAND_GRIP / scale
thumb_root = back @ (arm.matrix_world @ arm.pose.bones['thumb.R'].head)
knuckle = arm.data.bones['hand.R.001'].head_local if 'hand.R.001' in arm.data.bones else tail
f = PALM_FACING.normalized()
# the index finger's knuckle: the knuckle line's end on the thumb's side (the rig's fingers move as one, so its bone is
# the hand's middle): the hand's vertices near the knuckle's plane, the furthest toward the thumb
side = (thumb_root - fist)
side = (side - side.dot(d0) * d0 - side.dot(f) * f).normalized()
near = [v for v in verts if abs((v - knuckle).dot(d0)) < 0.008 / scale and (v - knuckle).length < 0.05 / scale]
if not near:
    near = sorted(verts, key=lambda v: abs((v - knuckle).dot(d0)))[:20]
index = max(near, key=lambda v: (v - knuckle).dot(side))
aim = (thumb_root + index) * 0.5
w = aim - fist
w = (w - w.dot(f) * f).normalized()
hit = tree.ray_cast(fist, w)
nook = hit[0] if hit[0] is not None else aim
p = (nook - fist) * scale
print('thumb root %s index knuckle %s' % (tuple(round(x, 3) for x in thumb_root), tuple(round(x, 3) for x in index)))
print('nook point (armature, model units, from the fist) %.4f %.4f %.4f; %.4f from the fist' % (*p, p.length))
print('game (NookPointR): new Vector3(%.4ff, %.4ff, %.4ff)' % (-p[0], p[2], -p[1]))
# The way the nook opens: halfway between the opened thumb's way and the fingers', square to the palm's facing (the side
# a handle in the nook lies on).
tdir = (back.to_3x3() @ (arm.matrix_world.to_3x3() @ (arm.pose.bones['thumb.R'].tail - arm.pose.bones['thumb.R'].head))).normalized()
opens = tdir + d0
opens = (opens - opens.dot(f) * f).normalized()
print('nook opens (armature) %.4f %.4f %.4f' % tuple(opens))
print('game (NookOpensR): new Vector3(%.4ff, %.4ff, %.4ff)' % (-opens[0], opens[2], -opens[1]))

out = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else None
if out:
    fw = back.inverted()
    sc = bpy.context.scene
    for name, at, col in (('NookMark', fw @ nook, (1, 0.1, 0.1, 1)), ('FistMark', fw @ fist, (0.1, 0.4, 1, 1)),
                          ('AimMark', fw @ aim, (0.1, 0.9, 0.2, 1))):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.006 / scale, location=at)
        ob = bpy.context.active_object
        ob.name = name
        m = bpy.data.materials.new(name)
        m.diffuse_color = col
        ob.data.materials.append(m)
        ob.show_in_front = True
    cam = bpy.data.objects.new('NC', bpy.data.cameras.new('NC'))
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.color_type = 'MATERIAL'
    sc.display.shading.show_xray = True
    sc.display.shading.xray_alpha = 0.6
    sc.render.resolution_x = sc.render.resolution_y = 420
    c = fw @ fist
    pal = (fw.to_3x3() @ f).normalized()
    for tag, dd in (('palm', -pal), ('edge', (fw.to_3x3() @ side).normalized() + pal * 0.2)):
        cam.location = c + dd.normalized() * (0.25 / scale)
        cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens = 50
        sc.render.filepath = out.replace('.png', '_' + tag + '.png')
        bpy.ops.render.render(write_still=True)
