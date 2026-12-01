"""Workbench renders of posed meshes worked out elsewhere (lab.py), whatever skinning made them.
jobs.npz: T, and a list of shots in shots.json: {"mesh": key of a [V,3] array in jobs.npz, "T": key of its triangles,
"centre", "dir", "scale", "out"}.   blender -b --factory-startup --python render_posed.py -- <jobs.npz> <shots.json>"""
import bpy, numpy as np, sys, json
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; J = np.load(a[0]); shots = json.load(open(a[1]))
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene; sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x = sc.render.resolution_y = 300
sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'OBJECT'; sh.show_cavity = True; sh.cavity_type = 'WORLD'
sh.show_object_outline = True; sc.display.render_aa = '8'; sc.render.image_settings.file_format = 'PNG'
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.clip_start = 0.1; cam.data.clip_end = 200
last = None; obs = []
for s in shots:
    if (s['mesh'], s['T']) != last:
        for o in obs: m = o.data; bpy.data.objects.remove(o)
        obs = []; last = (s['mesh'], s['T'])
        me = bpy.data.meshes.new('m'); me.from_pydata(J[s['mesh']].tolist(), [], J[s['T']].tolist()); me.shade_smooth()
        o = bpy.data.objects.new('m', me); o.color = (0.85, 0.68, 0.58, 1); sc.collection.objects.link(o); obs.append(o)
        w = bpy.data.objects.new('w', me); w.color = (0.2, 0.13, 0.1, 1); sc.collection.objects.link(w); obs.append(w)
        mod = w.modifiers.new('w', 'WIREFRAME'); mod.thickness = 0.012; mod.use_even_offset = False
    d = Vector(s['dir']).normalized(); cam.location = Vector(s['centre']) - d * 60
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler(); cam.data.ortho_scale = s['scale']
    sc.render.filepath = s['out']; bpy.ops.render.render(write_still=True)
print('RENDERED', len(shots))
