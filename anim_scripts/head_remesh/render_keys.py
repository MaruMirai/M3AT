# Renders Head_old beside Head with each shape key at 1 in turn, three quarters and side on.
#   blender -b <file.blend> --python anim_scripts/head_remesh/render_keys.py -- <out prefix>
import bpy, sys, math
from mathutils import Vector
argv=sys.argv[sys.argv.index('--')+1:]; out=argv[0]
sc=bpy.context.scene
objs=[bpy.data.objects['Head_old'],bpy.data.objects['Head']]
for o in sc.objects: o.hide_render = o not in objs
for i,o in enumerate(objs):
    o.hide_set(False); o.hide_render=False
    for md in o.modifiers: md.show_render=False
    o.location.x += (i-0.5)*11
    for p in o.data.polygons: p.use_smooth=True
sc.render.engine='BLENDER_WORKBENCH'; sc.display.shading.light='STUDIO'
sc.render.resolution_x=900; sc.render.resolution_y=480
cam=bpy.data.cameras.new('c'); cam.type='ORTHO'; cam.ortho_scale=21
co=bpy.data.objects.new('c',cam); sc.collection.objects.link(co); sc.camera=co
c=Vector((0,0,24.5))
keys=[k.name for k in objs[0].data.shape_keys.key_blocks[1:]]
for key in keys:
    for o in objs:
        for k in o.data.shape_keys.key_blocks[1:]: k.value = 1.0 if k.name==key else 0.0
    for name,az,el in [('q34',35,10),('side',80,0)]:
        a=math.radians(az); e=math.radians(el)
        d=Vector((math.sin(a)*math.cos(e), -math.cos(a)*math.cos(e), math.sin(e)))
        co.location=c+d*60; co.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
        sc.render.filepath=f'{out}_{key}_{name}.png'; bpy.ops.render.render(write_still=True)
