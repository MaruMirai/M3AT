"""Blender: renders every frame of one exported clip on a rig file, shaded with its wireframe over it, the work tool in the
hand as the game draws it (anim.txt's tool lines), from one camera held for the whole clip. Run it on two rig files with
the same clips to compare rigs (2026-12-04: the arm's roll read whole, Models/unused/v2body_rolltotal.blend).
   blender -b <rig.blend> --python render_clip_compare.py -- <clips.npz> <anim.txt> <clip> <out folder> [az el [step [full]]]
full: frame the whole figure (knee clips), not only from the hips up.
clips.npz: cache_anim.py's from that anim.txt. Writes <out>/<clip>_NNN.png. The rig's helper bones are worked out by its own
constraints and drivers, as the game's RigProgram does them; what the game adds while drawing (arms kept clear of the
trunk, support-hand grips, hem pins, garments) is not in these pictures."""
import bpy, sys, math, os, numpy as np
from mathutils import Matrix, Vector

a = sys.argv[sys.argv.index('--') + 1:]
D = np.load(a[0]); anim, clip, out = a[1], a[2], a[3]
az, el = (float(a[4]), float(a[5])) if len(a) > 5 else (30.0, 12.0)
step = int(a[6]) if len(a) > 6 else 1
full = len(a) > 7 and a[7] == 'full'
os.makedirs(out, exist_ok=True)
CR, gb, cl, fr, cn = D['R'], [str(b) for b in D['bones']], D['clip'], D['frame'], [str(n) for n in D['names']]
idx = np.where(cl == cn.index(clip))[0][::step]
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))

rig = bpy.data.objects['metarig']; arm = rig.data; body = bpy.data.objects['Body']; head = bpy.data.objects['Head']
for o in bpy.context.view_layer.objects:   # a mesh saved in Edit Mode isn't deformed by its Armature modifier
    if o.mode != 'OBJECT':
        bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='OBJECT')
if rig.animation_data: rig.animation_data.action = None
for o in bpy.data.objects:
    if o.type == 'MESH':
        keep = o in (body, head); o.hide_render = not keep; o.hide_viewport = not keep
        for m in o.modifiers: m.show_viewport = m.show_render = keep
if body.data.shape_keys:
    for kb in body.data.shape_keys.key_blocks[1:]: kb.value = 0

order = sorted(arm.bones, key=lambda b: len(b.parent_recursive))
src = {b.name: ('upper_arm' + b.name[7:] if b.name.startswith('arm_aim.') else b.name) for b in order}
live = 'arm_aim.L' in arm.bones   # the v2 rig; the v1 rig (Models/unused/pawnHumanRig_v1_body_2026-12-04.blend) poses its upper arm itself
def pose(r):
    # Only the clip bones' rotation mode: the driven helpers keep their Euler turns, or their drivers write to nothing.
    for b in order:
        if src[b.name] in gb:
            pb = rig.pose.bones[b.name]; pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = Matrix.Identity(4)
    K = {}
    for b in order:
        pk = K.get(b.parent.name) if b.parent else Matrix.Identity(4)
        if src[b.name] in gb:
            h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(r[gb.index(src[b.name])].tolist()).to_4x4() @ Matrix.Translation(-h)
            if live and b.name.startswith('upper_arm.'): continue   # the v2 rig's upper arm follows arm_aim
            rig.pose.bones[b.name].matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
        else: K[b.name] = pk
    rig.update_tag(); bpy.context.view_layer.update(); bpy.context.view_layer.update()

# The tool: anim.txt's line for this work clip (tool kind model side, then the rows of its place in the hand bone's rest
# frame, game model space), the OBJ as IsoRim loads it (z mirrored), this mod's Models first, then IsoRim's.
rigtxt = os.path.join(os.path.dirname(anim), 'rig.txt')
if os.path.exists(rigtxt):
    scale = next(float(l.split()[1]) for l in open(rigtxt) if l.startswith('scale '))
else:   # an export with no rig.txt (the v1 rig's): cells per unit from the head bone's rest height in anim.txt
    hb = next(l.split() for l in open(anim) if l.startswith('bone spine.006 '))
    scale = float(hb[3]) / (rig.matrix_world @ arm.bones['spine.006'].head_local).z
kind = clip[5:] if clip.startswith('work_') else clip
tool = None
for l in open(anim):
    p = l.split()
    if p and p[0] == 'tool' and p[1] == kind:
        tool = p; break
tool_ob, tool_m = None, None
if tool:
    for d in (os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons/Models"), os.path.expanduser('~/.local/share/Steam/steamapps/workshop/content/294100/3819577715/Models')):
        f = os.path.join(d, tool[2] + '.obj')
        if os.path.exists(f):
            bpy.ops.wm.obj_import(filepath=f, forward_axis='Y', up_axis='Z')   # the file's own numbers
            obs = list(bpy.context.selected_objects)
            for o in obs[1:]: o.select_set(True)
            bpy.context.view_layer.objects.active = obs[0]
            if len(obs) > 1: bpy.ops.object.join()
            tool_ob = bpy.context.view_layer.objects.active; tool_ob.color = (0.55, 0.5, 0.45, 1)
            break
    m = [float(x) for x in tool[4:16]]
    place = Matrix((m[0:4], m[4:8], m[8:12], (0, 0, 0, 1)))
    G = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1))) @ Matrix.Scale(scale, 4)   # Blender world -> game
    tool_m = G.inverted() @ place @ Matrix.Diagonal((1, 1, -1, 1))   # OBJ -> Blender world, at rest
    print('TOOL', tool[1], tool[2], tool[3], 'found' if tool_ob else 'missing')
def hand_move(side):
    n = 'hand.' + side
    return rig.matrix_world @ rig.pose.bones[n].matrix @ (rig.matrix_world @ arm.bones[n].matrix_local).inverted()

sc = bpy.context.scene; sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x = 720; sc.render.resolution_y = 900
sc.render.film_transparent = False; sc.render.image_settings.file_format = 'PNG'
sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'OBJECT'; sh.show_object_outline = True
sh.object_outline_color = (0.08, 0.05, 0.04); sh.show_specular_highlight = False; sc.display.render_aa = '8'
sc.view_settings.view_transform = 'Standard'
world = sc.world or bpy.data.worlds.new('w'); sc.world = world; world.color = (0.86, 0.86, 0.83)
for o in (body, head):
    o.color = (0.98, 0.6, 0.42, 1)
    for p in o.data.polygons: p.use_smooth = True
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.clip_start = 0.1; cam.data.clip_end = 500
d = Vector((-math.sin(math.radians(az)) * math.cos(math.radians(el)), math.cos(math.radians(az)) * math.cos(math.radians(el)), -math.sin(math.radians(el))))
q = d.to_track_quat('-Z', 'Y'); cam.rotation_euler = q.to_euler(); R = q.to_matrix().inverted()

def points():
    """The posed figure from the hips up (the arms are what these compare), in the camera's frame."""
    dg = bpy.context.evaluated_depsgraph_get(); P = []
    hips = (rig.matrix_world @ rig.pose.bones['spine'].head).z
    for o in (body, head):
        ev = o.evaluated_get(dg); P += [tuple(R @ w) for w in (ev.matrix_world @ v.co for v in ev.data.vertices) if full or w.z > hips - 1.0]
    return np.array(P)
# One camera for the whole clip: the figure's extent from the hips up over a sample of its frames.
lo, hi = np.full(3, 1e9), np.full(3, -1e9)
for i in idx[::max(1, len(idx) // 8)]:
    pose(CR[i]); P = points(); lo = np.minimum(lo, P.min(0)); hi = np.maximum(hi, P.max(0))
c = (lo + hi) / 2; cam.data.ortho_scale = max((hi[0] - lo[0]) * 900 / 720, hi[1] - lo[1]) * 1.12
cam.location = R.inverted() @ Vector((c[0], c[1], c[2])) - d * 200

wires = []
def make_wires():
    dg = bpy.context.evaluated_depsgraph_get()
    for o in (body, head):
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); w = bpy.data.objects.new('wire', me); w.matrix_world = o.matrix_world.copy()
        w.color = (0.25, 0.14, 0.1, 1); sc.collection.objects.link(w); mo = w.modifiers.new('w', 'WIREFRAME')
        mo.thickness = 0.018; mo.use_even_offset = False; mo.use_relative_offset = False; wires.append(w)
def drop_wires():
    for w in wires: me = w.data; bpy.data.objects.remove(w); bpy.data.meshes.remove(me)
    wires.clear()
for k, i in enumerate(idx):
    pose(CR[i])
    if tool_ob: tool_ob.matrix_world = hand_move(tool[3]) @ tool_m
    make_wires()
    sc.render.filepath = os.path.join(out, '%s_%03d.png' % (clip, k)); bpy.ops.render.render(write_still=True)
    drop_wires()
print('RENDERED', len(idx))
