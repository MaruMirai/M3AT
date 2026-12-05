# Renders heads side by side (smooth shaded, with their wireframe unless WIRE=0), six views, Workbench.
#   blender -b <file.blend> --python anim_scripts/head_remesh/render_heads.py -- <out prefix> Head_old,Head [sculpt.blend]
# With a sculpt file its Object_2 is added as "Sculpt" (name it in the list to draw it).
import bpy, sys, math
from mathutils import Vector
argv=sys.argv[sys.argv.index('--')+1:]
out=argv[0]; names=argv[1].split(',')
if len(argv)>2:
    with bpy.data.libraries.load(argv[2]) as (src,dst): dst.objects=['Object_2']
    o=dst.objects[0]; bpy.context.scene.collection.objects.link(o); o.name='Sculpt'
    o.modifiers.clear(); o.parent=None
sc=bpy.context.scene
for o in sc.objects: o.hide_render = o.name not in names
xoff=0
objs=[bpy.data.objects[n] for n in names]
import os
WIRE=os.environ.get('WIRE','1')=='1'
for o in objs:
    for p in o.data.polygons: p.use_smooth=True
for i,o in enumerate(objs):
    if o.parent and o.parent.type=='ARMATURE':
        for md in o.modifiers:
            if md.type=='ARMATURE': md.show_render=False
    o.location.x += (i-(len(objs)-1)/2)*11
    if o.name!='Sculpt' and WIRE:
        w=o.copy(); w.data=o.data.copy(); sc.collection.objects.link(w); w.modifiers.clear()
        if w.data.shape_keys:
            w.shape_key_clear()
        md=w.modifiers.new('wf','WIREFRAME'); md.thickness=0.035; md.use_replace=True
        mat=bpy.data.materials.new('wire'); mat.diffuse_color=(0.05,0.05,0.05,1); w.data.materials.clear(); w.data.materials.append(mat)
        w.hide_render=False
        # ShrinkHead etc at 0 is basis
sc.render.engine='BLENDER_WORKBENCH'
sc.display.shading.light='STUDIO'; sc.display.shading.color_type='MATERIAL'
sc.render.resolution_x=600*len(objs); sc.render.resolution_y=640
sc.display.shading.show_specular_highlight=False
cam=bpy.data.cameras.new('c'); cam.type='ORTHO'; cam.ortho_scale=11.5*max(1,len(objs))*1.0
co=bpy.data.objects.new('c',cam); sc.collection.objects.link(co); sc.camera=co
for i in range(len(objs)): pass
c=Vector((0,0,24.9))
for name,az,el in [('front',0,0),('q34',35,10),('side',90,0),('back',180,0),('top',0,70),('low34',30,-20)]:
    a=math.radians(az); e=math.radians(el)
    d=Vector((math.sin(a)*math.cos(e), -math.cos(a)*math.cos(e), math.sin(e)))
    co.location=c+d*60
    co.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
    sc.render.filepath=f'{out}_{name}.png'
    bpy.ops.render.render(write_still=True)
