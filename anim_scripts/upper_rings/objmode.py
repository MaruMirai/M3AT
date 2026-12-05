"""Saves a copy of a .blend switched to Object Mode (a file saved in Edit Mode poses with an empty Body).
  blender -b <in.blend> --python objmode.py -- <out.blend>"""
import bpy, sys
out = sys.argv[sys.argv.index('--') + 1]
for o in bpy.data.objects:
    if o.mode != 'OBJECT':
        bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED', out)
