"""Blender: close-ups of one eye from a saved gen_head.py head (front, and from above).
Run: blender -b <head.blend> -P closeup.py -- <out prefix> [objects to hide, by name prefix]"""
import bpy, math, sys
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
out, hide = argv[0], argv[1].split(",") if len(argv) > 1 and argv[1] else []
scn = bpy.context.scene
for o in scn.objects:
    if any(o.name.startswith(h) for h in hide): o.hide_render = True
scn.render.resolution_x = scn.render.resolution_y = 500
cam = scn.camera or bpy.data.objects.new("c", bpy.data.cameras.new("c"))
if not scn.camera:
    scn.collection.objects.link(cam); scn.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = 0.9
for name, d in (("front", Vector((0.15, -1, 0.05))), ("above", Vector((0.15, -1, 0.75)))):
    d.normalize()
    t = Vector((0.5, -0.7, 0.0)); cam.location = t + d * 10
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    scn.render.filepath = f"{out}_{name}.png"; bpy.ops.render.render(write_still=True)
