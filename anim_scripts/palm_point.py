"""Measures the palm of the body's right hand at rest: a point on its skin, from the fist (the HandGrip point along the
hand bone), and the way it faces, for holding weapons with their surface on the palm (Source/WeaponAnchors.cs,
PalmPointR and PalmFacingR; anim_scripts/preview.py, PALM_POINT and PALM_FACING). Run it again when the hand mesh changes
and copy the numbers into both (the game's are the armature's (x, y, z) as (-x, z, -y), as export_frames.py writes holds).

    /home/t/Programs/blender-5.2.3-linux-x64/blender -b Models/v2body.blend --python anim_scripts/palm_point.py

The hand's vertices (weighted over half to hand.R) are a flat cloud: its thinnest axis says which side the palm is on
(toward the thumb and the fingers' droop: below the hand at rest); the palm's facing is its own surface's (the hand's
faces turned that way, area-weighted: 22 degrees from that axis); the palm's point is where a
line from their middle along the facing comes out through the hand's skin: the middle of the palm's hollow. (Until
2026-12-07 it was the middle lifted to the furthest vertex along the facing, a pad by the fingers' roots, which on the
cupped palm is 0.012 model units above the hollow: a wide flat underside (the heavy SMG's) rested on the pads with the
hollow empty below it, Maru.) Model units from Blender's are export_frames.py's: the still pose made
FIGURE_HEIGHT (1.25) tall."""
import os, sys
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import walk

FIGURE_HEIGHT = 1.25

arm = walk.arm
body = bpy.data.objects['Body']
walk.set_gait(0.0)
walk.apply_pose(walk.stand_pose())
bpy.context.view_layer.update()
top = None
for part in walk.body_parts():   # the top of whichever part reaches highest (the head, if split), as preview.model_scale
    ev = part.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    part_top = max((part.matrix_world @ v.co).z for v in me.vertices)
    top = part_top if top is None else max(top, part_top)
    ev.to_mesh_clear()
scale = FIGURE_HEIGHT / top   # model units per Blender unit
group = body.vertex_groups['hand.R'].index
pts = np.array([tuple(body.matrix_world @ v.co) for v in body.data.vertices
                if any(g.group == group and g.weight > 0.5 for g in v.groups)])
middle = pts.mean(axis=0)
_, _, axes = np.linalg.svd(pts - middle)
facing = axes[2] if axes[2][2] < 0 else -axes[2]
along = (pts - middle) @ facing
bone = arm.data.bones['hand.R']
head, tail = np.array(arm.matrix_world @ bone.head_local), np.array(arm.matrix_world @ bone.tail_local)
fist = head + (tail - head) / np.linalg.norm(tail - head) * walk.HAND_GRIP / scale
pad = middle + facing * along.max()   # (the old point)
# the skin met along the facing from the middle: the hand's own faces (every corner weighted over half to the hand, its
# fingers or thumb: hand.R alone has too few to close the palm)
from mathutils import Vector
from mathutils.bvhtree import BVHTree
hand_groups = {g.index for g in body.vertex_groups if g.name in ('hand.R', 'thumb.R') or g.name.startswith(('hand.R.', 'thumb.R.'))}
inside = {v.index for v in body.data.vertices if sum(g.weight for g in v.groups if g.group in hand_groups) > 0.5}
faces = [tuple(pl.vertices) for pl in body.data.polygons if all(i in inside for i in pl.vertices)]
verts = [body.matrix_world @ v.co for v in body.data.vertices]
# The facing: the palm's own surface, its faces turned toward the cloud's thinnest axis, area-weighted. The thinnest axis
# itself is 22 degrees off it (the fingers' droop tilts the cloud), and a hand turned to face a gun by it came out tilted
# that much: half the palm in the gun, the other half hanging below it (Maru, 2026-12-07, the heavy SMG end on).
normal = np.zeros(3)
for pl in body.data.polygons:
    if all(i in inside for i in pl.vertices):
        nrm = np.array(body.matrix_world.to_3x3() @ pl.normal)
        if nrm @ facing > 0.5:
            normal += nrm * pl.area
print('thinnest axis %.4f %.4f %.4f; the palm surface %.1f degrees from it' % (*facing, np.degrees(np.arccos(np.clip(normal / np.linalg.norm(normal) @ facing, -1, 1)))))
facing = normal / np.linalg.norm(normal)
along = (pts - middle) @ facing
pad = middle + facing * along.max()
tree = BVHTree.FromPolygons(verts, faces)
hit = tree.ray_cast(Vector(middle), Vector(facing))
palm = np.array(hit[0]) if hit[0] is not None else pad
# The same on the hand as weapon clips pose it (walk.HANDS_HELD: the thumb opened to THUMB_OPEN cups the palm deeper),
# taken back into the hand bone's rest frame, which is how the point is used (turned with the hand).
walk.HANDS_HELD = True
walk.apply_pose(walk.stand_pose())
bpy.context.view_layer.update()
pb = arm.pose.bones['hand.R']
M = np.array(arm.matrix_world @ pb.matrix @ bone.matrix_local.inverted() @ arm.matrix_world.inverted())
R = M[:3, :3]
ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
me = ev.to_mesh()
pverts = [body.matrix_world @ v.co for v in me.vertices]
ev.to_mesh_clear()
pmid = np.array([tuple(pverts[i]) for i in range(len(pverts)) if any(g.group == group and g.weight > 0.5 for g in body.data.vertices[i].groups)]).mean(axis=0)
pfacing = R @ facing
ptree = BVHTree.FromPolygons(pverts, faces)
phit = ptree.ray_cast(Vector(pmid), Vector(pfacing))
held_palm = None
if phit[0] is not None:
    phead = np.array(arm.matrix_world @ pb.head)
    ptail = np.array(arm.matrix_world @ pb.tail)
    pfist = phead + (ptail - phead) / np.linalg.norm(ptail - phead) * walk.HAND_GRIP / scale
    held_palm = np.linalg.inv(R) @ (np.array(phit[0]) - pfist)   # rest frame, Blender units, from the rest fist
    print('held (thumb opened): palm point (armature, model units) %.4f %.4f %.4f; below the rest hollow %.4f' % (
        *(held_palm * scale), float((palm - fist - held_palm) @ facing) * scale))
walk.HANDS_HELD = False
if held_palm is not None:
    palm = fist + held_palm
print("palm hollow below the pad level: %.4f model units" % (float((pad - palm) @ facing) * FIGURE_HEIGHT / top))
p = (palm - fist) * scale
print('palm point (armature, model units) %.4f %.4f %.4f; facing %.4f %.4f %.4f' % (*p, *facing))
print('game (PalmPointR, PalmFacingR): new Vector3(%.4ff, %.4ff, %.4ff), new Vector3(%.4ff, %.4ff, %.4ff)'
      % (-p[0], p[2], -p[1], -facing[0], facing[2], -facing[1]))
print('hand thickness %.4f model units, from %d vertices' % ((along.max() - along.min()) * scale, len(pts)))
