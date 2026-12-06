"""Blender: poses a rig file (metarig, Body, Head) in chosen clip frames, taken as world turns from
Models/unused/shoulder_lift_data/clips.npz the way forearm_twist/pose_all.py does it, and renders each with Workbench on a
transparent film, shaded and with the wireframe over it. For devlog pictures comparing bodies (compare_bodies.py).
   blender -b <file.blend> --python render_pose_compare.py -- <shots.json> <out folder> <tag> [clips.npz]
(clips.npz: default the installed export's; a v2 export's own from cache_anim.py, as each skeleton has its own bake)
shots.json: [{"name", "clip", "frame", "az", "el", "centre" (or null: the posed figure's middle), "scale" (or null), "keys" (body shape keys)}];
writes <out>/<tag>_<name>.png and _wire.png, and <out>/<tag>_frames.json with the centre and scale each shot used."""
import bpy, sys, json, math, os, numpy as np
from mathutils import Matrix, Vector

a = sys.argv[sys.argv.index('--') + 1:]; shots = json.load(open(a[0])); out = a[1]; tag = a[2]
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
D = np.load(a[3] if len(a) > 3 else os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz'))
CR, gb, cl, fr, cn = D['R'], [str(b) for b in D['bones']], D['clip'], D['frame'], [str(n) for n in D['names']]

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
    if body.data.shape_keys:   # a shot's body shape keys ("keys": {name: value}), the rest 0
        for kb in body.data.shape_keys.key_blocks[1:]: kb.value = s.get('keys', {}).get(kb.name, 0)
    idx = np.where((cl == cn.index(s['clip'])) & (fr == s['frame']))[0]; assert len(idx), s
    r = CR[idx[0]].copy()
    if s.get('collar', 1) != 1:   # the clip's collar turn (shoulder against chest) scaled, each bone below keeping its own world turn
        from mathutils import Quaternion
        ch = Matrix(r[gb.index('spine.003')].tolist())
        for sd in 'LR':
            j = gb.index('shoulder.' + sd); q = (ch.inverted() @ Matrix(r[j].tolist())).to_quaternion()
            r[j] = np.array(ch @ Quaternion().slerp(q, s['collar']).to_matrix())
    if s.get('hand'):   # diagnosis: keep only the hand's roll about the forearm ('roll') or only its bend ('bend'), each side
        from mathutils import Quaternion
        for sd in 'LR':
            f, hj = Matrix(r[gb.index('forearm.' + sd)].tolist()), gb.index('hand.' + sd)
            ax = (arm.bones['hand.' + sd].head_local - arm.bones['forearm.' + sd].head_local).normalized()
            q = (f.inverted() @ Matrix(r[hj].tolist())).to_quaternion(); v = Vector((q.x, q.y, q.z)); p_ = ax * v.dot(ax)
            tw = Quaternion((q.w, p_.x, p_.y, p_.z)).normalized(); sw = q @ tw.inverted()
            r[hj] = np.array(f @ (tw if s['hand'] == 'roll' else sw).to_matrix())
            for fb in [b for b in gb if b.startswith(('hand.' + sd + '.', 'thumb.' + sd))]:   # the fingers carried with the hand's change
                r[gb.index(fb)] = np.array(Matrix(r[hj].tolist()) @ Matrix(CR[idx[0]][hj].tolist()).inverted() @ Matrix(CR[idx[0]][gb.index(fb)].tolist()))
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
json.dump(used, open(os.path.join(out, tag + '_frames.json'), 'w'))
print('RENDERED', len(shots))
