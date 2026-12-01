"""Makes a .blend to pose the loop-cut garments in: build_v2.sh's .blend (the body and the garments cut on it) with the
coats, skirts and dresses brought in on the same rig, each garment its own colour, only SHOWN visible (the others hidden,
to turn on in the outliner), the body in its base shape and the rig at rest.

  blender -b <folder>/v2_loop_garments.blend --python make_pose_blend.py -- <folder> <out.blend>"""
import bpy, colorsys, os, sys
from mathutils import Matrix
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

folder, out = (os.path.abspath(a) for a in sys.argv[sys.argv.index('--') + 1:][:2])
SHOWN = ('Pants', 'Shoes', 'BasicShirt')
ALSO = ('Duster', 'LabCoat', 'Robe', 'Burka', 'Skirt', 'SkirtLong', 'Dress', 'DressMini', 'SleevelessDress')
common.object_mode()
rig = bpy.data.objects['Body'].find_armature()
for pb in rig.pose.bones:
    pb.matrix_basis = Matrix.Identity(4)
garments = [o for o in bpy.data.objects if o.type == 'MESH' and 'from_loops' in o]
for n in ALSO:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(folder, n + '.glb'), disable_bone_shape=True)
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        if o.type == 'MESH':
            at = o.matrix_world.copy()
            for m in [m for m in o.modifiers if m.type == 'ARMATURE']:
                m.object = rig
            o.parent = rig
            o.matrix_world = at
            o.name = n
            garments.append(o)
    for o in new:
        if o.type != 'MESH':
            bpy.data.objects.remove(o)
for k, o in enumerate(sorted(garments, key=lambda o: o.name)):
    o.color = colorsys.hsv_to_rgb(k * 0.618 % 1.0, 0.55, 0.85) + (1.0,)
    o.hide_set(o.name not in SHOWN)
    o.hide_render = o.name not in SHOWN
bpy.data.objects['Body'].color = (0.88, 0.74, 0.65, 1.0)
for screen in bpy.data.screens:
    for area in screen.areas:
        for space in area.spaces:
            if space.type == 'VIEW_3D':
                space.shading.color_type = 'OBJECT'
bpy.context.view_layer.objects.active = rig
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
print('POSE %s: %d garments, shown: %s' % (out, len(garments), ', '.join(SHOWN)))
