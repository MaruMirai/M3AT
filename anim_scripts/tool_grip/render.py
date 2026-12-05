# Render fists on the handle: end-on sections (no view way) or from a way.  blender -b Models/v2body.blend --python anim_scripts/tool_grip/render.py -- '{"out":"/tmp/tool_grip/r","tag":"x","zoom":0.4,"cut":0.12,"shots":[["axe",0.0,["L"]],["pickaxe",0.5,["R",[1,-1,0.3]]]]}'
import sys, os, json, math, numpy as np, bpy
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts')
import walk
os.makedirs('/tmp/tool_grip', exist_ok=True)
from mathutils import Vector, Matrix
args = json.loads(sys.argv[sys.argv.index('--') + 1])
for k, v in args.get('set', {}).items(): setattr(walk, k, v)
MOD = "/home/t/Programs/rimworld/M3AT/M3AT: Maru's 3D Animated Toons/Models/"
ISO = os.path.expanduser('~/.local/share/Steam/steamapps/workshop/content/294100/3819577715/Models/')
G = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
rigobj = bpy.data.objects['metarig']; body = bpy.data.objects['Body']
if rigobj.animation_data: rigobj.animation_data.action = None
for o in list(bpy.data.objects):
    if o.type == 'MESH' and o is not body: o.hide_render = True; o.hide_viewport = True
if body.data.shape_keys:
    for kb in body.data.shape_keys.key_blocks[1:]: kb.value = 0
def load(name):
    p = MOD + name + '.obj'
    if not os.path.exists(p): p = ISO + name + '.obj'
    vs, fs = [], []
    for line in open(p):
        if line.startswith('v '): x, y, z = map(float, line.split()[1:4]); vs.append((-x, -z, y))
        elif line.startswith('f '): fs.append([int(t.split('/')[0]) - 1 for t in line.split()[1:]])
    me = bpy.data.meshes.new(name); me.from_pydata(vs, [], fs); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    return o
for m in body.modifiers: print('MOD', m.name, m.type, m.show_viewport, m.show_render); m.show_render = m.show_viewport
sc = bpy.context.scene; sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'
sc.display.shading.show_xray = args.get('xray', False); sc.display.shading.xray_alpha = 0.5
sc.render.resolution_x = sc.render.resolution_y = 420
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'
tools = {}
for shot, (kind, t, view) in enumerate(args['shots']):
    model = {'pickaxe': 'tool_pickaxe', 'axe': 'tool_felling_axe'}[kind]
    if model not in tools: tools[model] = load(model)
    for o in tools.values(): o.hide_render = True
    tool = tools[model]; tool.hide_render = False
    held = walk.take_held(kind)   # first: it poses the rig (take_at's rig_drift)
    X, _ = walk.take_at(kind, t); walk.apply_pose(X); bpy.context.view_layer.update()
    hand = rigobj.matrix_world @ rigobj.pose.bones['hand.R'].matrix @ rigobj.data.bones['hand.R'].matrix_local.inverted()
    tool.matrix_world = hand @ held
    side = view[0]
    hb = rigobj.pose.bones['hand.' + side]; c = rigobj.matrix_world @ (hb.head + hb.tail) / 2
    if len(view) < 2 or not view[1]:
        # the fist's place on the handle line: the hand's middle dropped onto the handle
        M = hand @ held; o = M.translation; a = (M.to_3x3() @ Vector((0, 0, 1))).normalized(); c = o + a * (c - o).dot(a)
    way = (rigobj.matrix_world.to_3x3() @ (hand @ held).to_3x3() @ Vector((0, 0, 1))).normalized()
    d = Vector(view[1]).normalized() if len(view) > 1 and view[1] else way   # look along the handle by default
    cam.data.ortho_scale = args.get("zoom", 0.7) * walk.LEG
    cam.location = c + d * 60; cam.data.clip_end = 500; cam.data.clip_start = 60 - args.get('cut', 99) * walk.LEG; cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = '%s/%s_%02d_%s_%.2f_%s.png' % (args['out'], args.get('tag', ''), shot, kind, t, side + ('a' if len(view) > 1 and view[1] else ''))
    bpy.ops.render.render(write_still=True)
print('RENDERED')
