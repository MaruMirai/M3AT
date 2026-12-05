"""Shoulder close-ups with the wire drawn and chosen vertices marked: -- <out prefix>"""
import bpy, sys, math, numpy as np
out = sys.argv[sys.argv.index('--') + 1]
ob = bpy.data.objects; sc = bpy.context.scene
MARK = [403, 404, 405, 406, 407, 408, 409, 410]
for o in ob: o.hide_render = o.name not in ('Body', 'Body_realistic')
# (ShrinkHead as the file opens: its default head, DEFAULT_HEADS in build_blend.py)
sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x = 800; sc.render.resolution_y = 700
sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'
for o in ('Body', 'Body_realistic'):
    m = ob[o].modifiers.new('wire', 'WIREFRAME'); m.thickness = 0.02; m.use_replace = False; m.use_even_offset = False
# marker balls on the chosen vertices, following the evaluated (keyed) mesh
dg = bpy.context.evaluated_depsgraph_get()
for o in ('Body', 'Body_realistic'):
    e = ob[o].evaluated_get(dg); me = e.to_mesh()
    for i in MARK:
        p = e.matrix_world @ me.vertices[i].co
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07, location=p); s = bpy.context.object
        mat = bpy.data.materials.new('red'); mat.diffuse_color = (1, 0, 0, 1); s.data.materials.append(mat)
    e.to_mesh_clear()
sc.display.shading.color_type = 'MATERIAL'
for o in ('Body', 'Body_realistic'):
    mat = bpy.data.materials.new('grey'); mat.diffuse_color = (0.7, 0.7, 0.7, 1)
    ob[o].data.materials.clear(); ob[o].data.materials.append(mat)
cam = ob.new('C', bpy.data.cameras.new('C')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'
for name, x0, z0, sz in (('chibi', 0, 18.3, 7), ('real', 24, 24.0, 7)):
    for v, off, rot in (('front', (3, -40, 0), (90, 0, 0)), ('top', (3, -6, 40), (8, 0, 0)), ('side', (40, 0, 0), (90, 0, 90)), ('back', (3, 40, 0), (90, 0, 180))):
        cam.location = (x0 + off[0], off[1], z0 + off[2]); cam.rotation_euler = [math.radians(a) for a in rot]; cam.data.ortho_scale = sz
        sc.render.filepath = '%s_%s_%s.png' % (out, name, v); bpy.ops.render.render(write_still=True)
