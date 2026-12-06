"""Measures the palm of the body's right hand at rest: a point on its skin, from the fist (the HandGrip point along the
hand bone), and the way it faces, for holding weapons with their surface on the palm (Source/WeaponAnchors.cs,
PalmPointR and PalmFacingR; anim_scripts/preview.py, PALM_POINT and PALM_FACING). Run it again when the hand mesh changes
and copy the numbers into both (the game's are the armature's (x, y, z) as (-x, z, -y), as export_frames.py writes holds).

    /home/t/Programs/blender-5.2.3-linux-x64/blender -b Models/v2body.blend --python anim_scripts/palm_point.py

The hand's vertices (weighted over half to hand.R) are a flat cloud: its thinnest axis is the palm's facing, toward the
side the thumb and the fingers' droop are on (below the hand at rest: the palm faces down); the palm's point is the
furthest of them along it from their middle. Model units from Blender's are export_frames.py's: the still pose made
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
palm = middle + facing * along.max()
bone = arm.data.bones['hand.R']
head, tail = np.array(arm.matrix_world @ bone.head_local), np.array(arm.matrix_world @ bone.tail_local)
fist = head + (tail - head) / np.linalg.norm(tail - head) * walk.HAND_GRIP / scale
p = (palm - fist) * scale
print('palm point (armature, model units) %.4f %.4f %.4f; facing %.4f %.4f %.4f' % (*p, *facing))
print('game (PalmPointR, PalmFacingR): new Vector3(%.4ff, %.4ff, %.4ff), new Vector3(%.4ff, %.4ff, %.4ff)'
      % (-p[0], p[2], -p[1], -facing[0], facing[2], -facing[1]))
print('hand thickness %.4f model units, from %d vertices' % ((along.max() - along.min()) * scale, len(pts)))
