"""The same body under dual quaternions (the Armature modifier's Preserve Volume), in a new file.  -- <out.blend>"""
import bpy, sys, os
out = os.path.abspath(sys.argv[sys.argv.index('--') + 1]); assert out != bpy.data.filepath
for m in bpy.data.objects['Body'].modifiers:
    if m.type == 'ARMATURE': m.use_deform_preserve_volume = True
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('DQ', out)
