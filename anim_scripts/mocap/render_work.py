# Renders a work stroke from a tracker take (walk.TOOL_TAKES' kind) as the export bakes it (walk.work_at, through
# apply_pose), its tool carried in the right hand as the game carries it (the export's tool line: walk.take_held), to
# look over a take's stroke with its tool before exporting.
#   blender -b Models/v2body.blend --python anim_scripts/mocap/render_work.py -- <kind> <out folder> [--frames N]
#       [--cams yaw,yaw] [--exec '...']
# Writes v<camera>_NNNN.png per frame (the views' ways round from in front, degrees; default 30,90) and prints one
# WORK line a frame: the tool's lowest point over the floor (cells, at the standard grown size), for a tool that should
# touch the ground (a broom's bristles).
import bpy, math, os, sys
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
kind, out = args[0], args[1]
def opt(key, default=None):
    return args[args.index(key) + 1] if key in args else default
if opt('--exec'):
    exec(opt('--exec'), vars(walk))
os.makedirs(out, exist_ok=True)
rig = walk.arm
if rig.animation_data:
    rig.animation_data.action = None
take = walk.TOOL_CLIPS[kind]
frames = int(opt('--frames', take['frames']))

body = walk.body_parts()
for o in body:
    if o.mode != 'OBJECT':
        with bpy.context.temp_override(active_object=o, object=o, selected_objects=[o]):
            bpy.ops.object.mode_set(mode='OBJECT')
for o in bpy.data.objects:
    if o.type == 'MESH':
        o.hide_render = o not in body

def material(nm, rgb):
    m = bpy.data.materials.get(nm) or bpy.data.materials.new(nm)
    m.diffuse_color = (rgb[0], rgb[1], rgb[2], 1)
    return m
skin = material('_skin', (0.85, 0.68, 0.56))
for o in body:
    if not o.data.materials:
        o.data.materials.append(skin)
    for i in range(len(o.data.materials)):
        o.data.materials[i] = skin

scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.color_type = 'MATERIAL'
scene.display.shading.show_shadows = True
scene.display.shading.show_cavity = True
scene.render.resolution_x = 480
scene.render.resolution_y = 480

# Blender units a cell, at the standard grown size (the figure FIGURE_HEIGHT x GAME_SCALE cells tall).
walk.apply_pose(walk.stand_pose())
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
height = max((o.matrix_world @ v.co).z for o in body for v in o.evaluated_get(dg).to_mesh().vertices)
per_cell = height / (1.25 * walk.GAME_SCALE)

bpy.ops.mesh.primitive_plane_add(size=height * 4, location=(0, 0, 0))
bpy.context.object.data.materials.append(material('_floor', (0.35, 0.36, 0.33)))

# The tool's model, read as preview.py's draw_tool reads it: this mod's own first, else IsoRim's.
model = walk.WORK[kind]['tool']
here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
own = os.path.join(here, "M3AT: Maru's 3D Animated Toons", 'Models', model + '.obj')
isorim = os.path.expanduser('~/.local/share/Steam/steamapps/workshop/content/294100/3819577715/Models/' + model + '.obj')
vs, fs = [], []
with open(own if os.path.exists(own) else isorim) as f:
    for line in f:
        q = line.split()
        if q and q[0] == 'v':
            x, y, z = map(float, q[1:4])
            vs.append((-x, z, y))
        elif q and q[0] == 'f':
            fs.append([int(i.split('/')[0]) - 1 for i in q[1:]])
me = bpy.data.meshes.new('tool')
me.from_pydata(vs, [], fs)
tool = bpy.data.objects.new('tool', me)
me.materials.append(material('_tool', (0.55, 0.42, 0.25)))
scene.collection.objects.link(tool)
held = walk.take_held(kind)

cams = []
target = Vector((0, -height * 0.15, height * 0.4))
for yaw in [float(v) for v in opt('--cams', '30,90').split(',')]:
    cd = bpy.data.cameras.new('c%d' % yaw)
    cd.type = 'ORTHO'
    cd.ortho_scale = height * 1.6
    c = bpy.data.objects.new('c%d' % yaw, cd)
    scene.collection.objects.link(c)
    a = math.radians(yaw)
    c.location = target + Vector((math.sin(a) * height * 4, -math.cos(a) * height * 4, height * 0.6))
    c.rotation_euler = (target - c.location).to_track_quat('-Z', 'Y').to_euler()
    cams.append(c)

lows = []
for f in range(frames):
    X, _ = walk.work_at(f / frames, kind)
    walk.apply_pose(X)
    bpy.context.view_layer.update()
    pb = rig.pose.bones['hand.R']
    hand = pb.matrix @ rig.data.bones['hand.R'].matrix_local.inverted()
    tool.matrix_world = rig.matrix_world @ hand @ held
    bpy.context.view_layer.update()
    low = min((tool.matrix_world @ v.co).z for v in me.vertices) / per_cell
    lows.append(low)
    print('WORK frame %d: the tool\'s lowest point %.3f cells over the floor' % (f, low))
    for i, c in enumerate(cams):
        scene.camera = c
        scene.render.filepath = os.path.join(out, 'v%d_%04d.png' % (i, f))
        bpy.ops.render.render(write_still=True)
print('WORK %s: the tool\'s lowest point %.3f .. %.3f cells over the floor' % (kind, min(lows), max(lows)))
