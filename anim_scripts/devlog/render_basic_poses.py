"""Blender: poses a rig file (metarig, Body, Head) in a few plain test poses (knee bend, arms by the sides, elbow bend, arm lifted) given as
world turns of chosen bones, and renders each with Workbench (shaded and wireframe), as render_pose_compare.py does for clip frames.
For comparing the old and v2 bodies (compare_basic_poses.py).
   blender -b <file.blend> --python render_basic_poses.py -- <shots.json> <out folder> <tag> <clips.npz (for the bone list)> [save folder for posed .blend copies]
shots.json: [{"name", "pose": knee|sides|elbow|lift, "az", "el", "centre", "scale", "bone" and "at" (a close-up's middle),
  "thigh", "shin" (knee: the thigh's and shin's world turns forward, degrees, negative forward), "lift" (the arm's angle from hanging),
  "both" (lift: both arms), "bend" (sides whose elbow is bent with the forearm forward, as in the elbow pose, e.g. "L"),
  "keys" ({body shape key: value}, the rest 0)}]."""
import bpy, sys, json, math, os, numpy as np
from mathutils import Matrix, Vector, Euler

a = sys.argv[sys.argv.index('--') + 1:]; shots = json.load(open(a[0])); out = a[1]; tag = a[2]
D = np.load(a[3]); gb = [str(b) for b in D['bones']]; SAVE = a[4] if len(a) > 4 else None
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; head = bpy.data.objects['Head']; arm = rig.data
for o in bpy.context.view_layer.objects:   # the files are often saved in Edit Mode, where the Armature modifier doesn't run
    if o.mode != 'OBJECT':
        bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='OBJECT')
if rig.animation_data: rig.animation_data.action = None
rig.data.pose_position = 'POSE'
for o in bpy.data.objects:
    if o.type == 'MESH':
        keep = o in (body, head); o.hide_render = not keep; o.hide_viewport = not keep
        for m in o.modifiers: m.show_viewport = m.show_render = keep
if body.data.shape_keys:
    for kb in body.data.shape_keys.key_blocks[1:]: kb.value = 0

def build_r(pname, s={}):
    """Every bone's world turn about its own head: identity, and the named bones (with all below them) turned."""
    R = [np.eye(3) for _ in gb]
    def desc(x):
        out_ = []
        for b in order:
            if b.name == x or x in [p.name for p in b.parent_recursive]:
                n = src[b.name]
                if n in gb and n not in out_: out_.append(n)
        return out_
    def put(x, Q):
        for n in desc(x): R[gb.index(n)] = np.array(Q.to_matrix() if hasattr(Q, 'to_matrix') else Q)
    def hang(sd, tilt=8):   # the upper arm turned to hang nearly straight down, tilted out a little from the body
        b = arm.bones['upper_arm.' + sd]; d0 = (b.tail_local - b.head_local).normalized(); side = 1 if b.head_local.x > 0 else -1
        Q = d0.rotation_difference(Vector((side * math.sin(math.radians(tilt)), 0, -math.cos(math.radians(tilt)))))
        put('upper_arm.' + sd, Q); return Q
    rx = lambda deg: Euler((math.radians(deg), 0, 0)).to_matrix()
    if pname == 'sides':
        for sd in 'LR': hang(sd)
    elif pname == 'elbow':
        for sd in 'LR': Q = hang(sd); put('forearm.' + sd, rx(-100) @ Q.to_matrix())
    elif pname == 'lift':
        hang('R')
        b = arm.bones['upper_arm.L']; d0 = (b.tail_local - b.head_local).normalized(); side = 1 if b.head_local.x > 0 else -1
        lift = math.radians(s.get('lift', 150))
        for sd in ('LR' if s.get('both') else 'L'):
            b = arm.bones['upper_arm.' + sd]; d0 = (b.tail_local - b.head_local).normalized(); side = 1 if b.head_local.x > 0 else -1
            put('upper_arm.' + sd, d0.rotation_difference(Vector((side * math.sin(lift), 0, -math.cos(lift)))))
    elif pname == 'knee':
        put('thigh.L', rx(s.get('thigh', -70))); put('shin.L', rx(s.get('shin', 40)))
    else: raise SystemExit('no pose ' + pname)
    for sd in s.get('bend', ''):
        Q = hang(sd); put('forearm.' + sd, rx(-100) @ Q.to_matrix())
    return np.array(R)

order = sorted(arm.bones, key=lambda b: len(b.parent_recursive)); names = [b.name for b in order]
src = {n: ('upper_arm' + n[7:] if n.startswith('arm_aim.') else n) for n in names}; live = 'arm_aim.L' in arm.bones
def pose(r):
    # Only the bones the clips pose: the rig's driven helpers (arm_roll, fore_free, fore_roll, arm_hinge, arm_mid) take Euler
    # turns, and turned to quaternions their drivers write to a channel nothing reads, so the forearm's rings never rolled in
    # these pictures (until 2026-12-04).
    for b in order:
        if src[b.name] in gb:
            pb = rig.pose.bones[b.name]; pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = Matrix.Identity(4)
    K = {}
    for b in order:
        pk = K.get(b.parent.name) if b.parent else Matrix.Identity(4); pb = rig.pose.bones[b.name]
        if src[b.name] in gb:
            h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(r[gb.index(src[b.name])].tolist()).to_4x4() @ Matrix.Translation(-h)
            if live and b.name.startswith('upper_arm.'): continue   # the v2 rig's upper arm follows arm_aim by constraints
            pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
        else: K[b.name] = pk
    rig.update_tag(); bpy.context.view_layer.update(); bpy.context.view_layer.update()

sc = bpy.context.scene; sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x = 900; sc.render.resolution_y = 1100
sc.render.film_transparent = True; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'OBJECT'; sh.show_cavity = True; sh.cavity_type = 'BOTH'
sh.cavity_ridge_factor = 0.6; sh.cavity_valley_factor = 1.0; sh.show_object_outline = True; sh.object_outline_color = (0.08, 0.05, 0.04)
sh.show_specular_highlight = False; sc.display.render_aa = '16'; sc.view_settings.view_transform = 'Standard'
for o in (body, head): o.color = (0.98, 0.6, 0.42, 1)
for o in (body, head):
    for p in o.data.polygons: p.use_smooth = True
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.clip_start = 0.1; cam.data.clip_end = 500
# the wireframe: a copy of each mesh's evaluated shape with a thin Wireframe modifier, shown only in the wire shots
wires = []
def make_wires():
    dg = bpy.context.evaluated_depsgraph_get()
    for o in (body, head):
        if o.hide_render: continue
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); w = bpy.data.objects.new('wire', me); w.matrix_world = o.matrix_world.copy()
        w.color = (0.25, 0.14, 0.1, 1); sc.collection.objects.link(w); m = w.modifiers.new('w', 'WIREFRAME')
        m.thickness = 0.018; m.use_even_offset = False; m.use_relative_offset = False; wires.append(w)
def drop_wires():
    for w in wires: me = w.data; bpy.data.objects.remove(w); bpy.data.meshes.remove(me)
    wires.clear()

used = {}
for s in shots:
    if body.data.shape_keys:
        for kb in body.data.shape_keys.key_blocks[1:]: kb.value = s.get('keys', {}).get(kb.name, 0)
    r = build_r(s['pose'], s)
    pose(r)
    dg = bpy.context.evaluated_depsgraph_get(); P = []
    for o in (body, head):
        ev = o.evaluated_get(dg); P += [ev.matrix_world @ v.co for v in ev.data.vertices]
    P = np.array([tuple(p) for p in P]); lo, hi = P.min(0), P.max(0)
    az, el = math.radians(s.get('az', 30)), math.radians(s.get('el', 10))
    d = Vector((-math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), -math.sin(el)))   # looking along d; az 0 = from the front (-y)
    ctr = Vector(s['centre']) if s.get('centre') else Vector(tuple((lo + hi) / 2))
    if s.get('bone'):   # a close-up: centred on a bone's posed point, `at` of the way from head to tail
        pb = rig.pose.bones[s['bone']]; t = s.get('at', 0.0); ctr = rig.matrix_world @ (pb.head.lerp(pb.tail, t))
    q = d.to_track_quat('-Z', 'Y'); cam.rotation_euler = q.to_euler(); cam.location = ctr - d * 200
    if s.get('scale'): scale = s['scale']
    else:   # fit the figure as the camera sees it, with a margin
        R = q.to_matrix().inverted(); C = np.array([tuple(R @ Vector(tuple(p))) for p in P])
        scale = max((C[:, 0].max() - C[:, 0].min()) * 1.1 * 1100 / 900, (C[:, 1].max() - C[:, 1].min()) * 1.1)   # ortho_scale spans the taller side
        cx = (C[:, 0].max() + C[:, 0].min()) / 2; cy = (C[:, 1].max() + C[:, 1].min()) / 2
        ctr = q.to_matrix() @ Vector((cx, cy, (R @ ctr).z)); cam.location = ctr - d * 200
    head.hide_render = bool(s.get('hide_head'))
    cam.data.ortho_scale = scale; used[s['name']] = dict(centre=list(ctr), scale=scale)
    sc.render.filepath = os.path.join(out, '%s_%s.png' % (tag, s['name'])); bpy.ops.render.render(write_still=True)
    make_wires(); sc.render.filepath = os.path.join(out, '%s_%s_wire.png' % (tag, s['name'])); bpy.ops.render.render(write_still=True); drop_wires()
    if SAVE: os.makedirs(SAVE, exist_ok=True); bpy.ops.wm.save_as_mainfile(filepath=os.path.join(SAVE, '%s_%s.blend' % (s['name'], tag)), copy=True)
json.dump(used, open(os.path.join(out, tag + '_frames.json'), 'w'))
print('RENDERED', len(shots))
