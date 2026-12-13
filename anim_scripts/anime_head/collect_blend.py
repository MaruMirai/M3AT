"""Blender: gather generated heads (gen_head.py's per-head .blend files) into one file, each in
its own collection under an empty, laid out in a row with its name over it; a sun and a camera
for the toon look. Run: blender -b --factory-startup -P collect_blend.py -- <out.blend> <dir> <tag>[=label] ..."""
import bpy, sys, os, math
argv = sys.argv[sys.argv.index("--") + 1:]
out, d, tags = argv[0], argv[1], argv[2:]
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
scn = bpy.context.scene
for i, t in enumerate(tags):
    tag, _, label = t.partition("="); label = label or tag
    col = bpy.data.collections.new(label); scn.collection.children.link(col)
    with bpy.data.libraries.load(os.path.join(d, tag + ".blend"), link=False) as (src, dst):
        dst.objects = list(src.objects)
    root = bpy.data.objects.new(label, None); col.objects.link(root)
    root.location = ((i % 5) * 3.0, 0, -(i // 5) * 4.5)
    for o in dst.objects:
        if o is None: continue
        col.objects.link(o)
        if o.parent is None: o.parent = root
    txt = bpy.data.curves.new(label + "_name", "FONT"); txt.body = label; txt.size = 0.3; txt.align_x = "CENTER"
    to = bpy.data.objects.new(label + "_name", txt); col.objects.link(to)
    to.parent = root; to.location = (0, 0, 2.3); to.rotation_euler = (math.radians(90), 0, 0)
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 3.0; sun.use_shadow = False
so = bpy.data.objects.new("sun", sun); scn.collection.objects.link(so); so.rotation_euler = (math.radians(50), 0, math.radians(-25))
cam = bpy.data.cameras.new("cam"); cam.type = "ORTHO"; cam.ortho_scale = 3.3
co = bpy.data.objects.new("cam", cam); scn.collection.objects.link(co); scn.camera = co
co.location = (0, -10, 0.25); co.rotation_euler = (math.radians(90), 0, 0)
scn.render.engine = "BLENDER_EEVEE"; scn.view_settings.view_transform = "Standard"
scn.world = scn.world or bpy.data.worlds.new("w")
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=out)
print("SAVED", out, len(bpy.data.objects), "objects")
