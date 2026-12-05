# Renders Head_old beside Head with a UV grid on them, to see the new face's UVs carry on from the old head's.
#   blender -b <file.blend> --python anim_scripts/head_remesh/render_uv.py -- <out prefix>
import bpy, sys, math
from mathutils import Vector
out=sys.argv[sys.argv.index('--')+1]
img=bpy.data.images.new('grid',1024,1024); img.generated_type='COLOR_GRID'
mat=bpy.data.materials.new('uvm'); mat.use_nodes=True
nt=mat.node_tree; tex=nt.nodes.new('ShaderNodeTexImage'); tex.image=img
bsdf=nt.nodes['Principled BSDF']; nt.links.new(tex.outputs['Color'],bsdf.inputs['Base Color'])
sc=bpy.context.scene
objs=[bpy.data.objects['Head_old'],bpy.data.objects['Head']]
for o in sc.objects: o.hide_render = o not in objs
for i,o in enumerate(objs):
    o.hide_set(False); o.hide_render=False
    for md in o.modifiers: md.show_render=False
    o.location.x += (i-0.5)*11
    o.data.materials.clear(); o.data.materials.append(mat)
    for p in o.data.polygons: p.use_smooth=True
sc.render.engine='BLENDER_WORKBENCH'; sc.display.shading.light='FLAT'; sc.display.shading.color_type='TEXTURE'
sc.render.resolution_x=1200; sc.render.resolution_y=640
cam=bpy.data.cameras.new('c'); cam.type='ORTHO'; cam.ortho_scale=23
co=bpy.data.objects.new('c',cam); sc.collection.objects.link(co); sc.camera=co
c=Vector((0,0,24.9))
for name,az,el in [('front',0,0),('q34',35,10),('low',20,-35)]:
    a=math.radians(az); e=math.radians(el)
    d=Vector((math.sin(a)*math.cos(e), -math.cos(a)*math.cos(e), math.sin(e)))
    co.location=c+d*60; co.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
    sc.render.filepath=f'{out}_{name}.png'; bpy.ops.render.render(write_still=True)
