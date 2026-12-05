"""Blender: copies helper bones (with their constraints, drivers and settings) and the weights that use them from one v2
body file to another, for the hips, waist, forearms and wrists only. The shoulder, the neck, the upper arm and the
elbow's own weights stay the target's.
  blender -b <target.blend> --python merge_helpers.py -- <source.blend> <out.blend> <taken.json> <t1|t2>
t1: task 1's hip half turns (v2body_night_weights.blend). t2: task 2's hip, waist, forearm and wrist helpers
(v2body_night_helpers_softgroin.blend). t2w: task 2's waist, forearm and wrist helpers only. Vertices are matched by place, so the target may have a different shoulder
ring. A vertex is taken if its weights differ and: below the neck and off the arm, neither file gives it over 0.02 of
anything of the shoulder's or arm's; or past the elbow, the source gives it only to the forearm, hand and their helpers.
Thumb weights go to the hand (Maru wants no thumb bones). Never saves over its input."""
import bpy, sys, os, json
from mathutils import Vector
src_f, out, taken_f, which = sys.argv[sys.argv.index('--') + 1:]
out = os.path.abspath(out); assert out != os.path.abspath(bpy.data.filepath)
FAM = {'t1': ['hip_half'], 't2': ['hip_half', 'thigh_swing', 'push_glute', 'push_groin', 'push_hip', 'half_spine.001', 'half_spine.002',
                                  'push_belly', 'push_back', 'fore_twist_src', 'fore_twist', 'wrist_half'],
       't2w': ['half_spine.001', 'half_spine.002', 'push_belly', 'push_back', 'fore_twist_src', 'fore_twist', 'wrist_half']}[which]
# t1 and t2w take only vertices the source puts on one of their helpers, so they can go one on the other (t2w first,
# then t1 for the hips: task 1's hips, task 2's waist and forearm)
NEED = which in ('t1', 't2w')
SH = ('shoulder', 'upper_arm', 'arm_half', 'push_delt', 'push_pit', 'arm_swing', 'elbow_half', 'elbow_crease', 'blade', 'arm_ring_front', 'arm_ring_up', 'arm_ring_back', 'arm_ring_under')
FORE = ('forearm', 'hand', 'fore_twist', 'wrist_half')
rig, body = bpy.data.objects['metarig'], bpy.data.objects['Body']
with bpy.data.libraries.load(os.path.abspath(src_f)) as (a, b): b.objects = ['metarig', 'Body']
srig, sbody = b.objects
for o in (srig, sbody): bpy.context.scene.collection.objects.link(o)
bpy.context.view_layer.update()
assert all(abs(srig.matrix_world[i][j] - rig.matrix_world[i][j]) < 1e-6 for i in range(4) for j in range(4))
base = lambda n: n[:-2] if n.endswith(('.L', '.R')) else n
names = [x.name for x in sorted(srig.data.bones, key=lambda x: len(x.parent_recursive)) if base(x.name) in FAM]
assert not [n for n in names if n in rig.data.bones], 'already there'
for n in names:   # what a helper hangs from and reads must be in both, and in the same place
    for m in [srig.data.bones[n].parent.name] + [c.subtarget for c in srig.pose.bones[n].constraints]:
        assert m in names or (m in rig.data.bones and (rig.data.bones[m].head_local - srig.data.bones[m].head_local).length < 1e-4), (n, m)
# ---- the weights to take, worked out before anything changes
def weights(o, r):
    g = {x.index: x.name for x in o.vertex_groups}; d = {x.name for x in r.data.bones if x.use_deform}; W = []
    for v in o.data.vertices:
        w = {g[e.group]: e.weight for e in v.groups if e.weight > 1e-6 and g[e.group] in d}; s = sum(w.values()) or 1; W.append({k: x / s for k, x in w.items()})
    return W
TW, SW = weights(body, rig), weights(sbody, srig); mw, sm = body.matrix_world, sbody.matrix_world
at = {tuple(round(c, 3) for c in (sm @ v.co)): v.index for v in sbody.data.vertices}; take, left = {}, {}
for v in body.data.vertices:
    p = mw @ v.co; j = next((at[k] for dx in (0, .001, -.001) for dy in (0, .001, -.001) for dz in (0, .001, -.001)
                             for k in [(round(round(p.x, 3) + dx, 3), round(round(p.y, 3) + dy, 3), round(round(p.z, 3) + dz, 3))] if k in at), None)
    if j is None: continue
    w = {}
    for k, x in SW[j].items(): k = 'hand.' + k.split('.')[1] if k.startswith('thumb.') else k; w[k] = w.get(k, 0) + x
    t = TW[v.index]
    if sum(abs(w.get(k, 0) - t.get(k, 0)) for k in set(w) | set(t)) / 2 < 0.01: continue
    arm = lambda q: sum(x for k, x in q.items() if k.split('.')[0] in SH)
    if abs(p.x) > 4.2 and p.z < 17.5: ok = all(k.split('.')[0] in FORE for k in w) and all(k.split('.')[0] in FORE for k in t); reg = 'forearm and hand'
    else: ok = max(arm(w), arm(t)) <= 0.02 and p.z < 19.3; reg = 'hips and waist'
    if NEED and not any(base(k) in FAM for k in w): ok = False
    if ok and all(base(k) in FAM or k in rig.data.bones for k in w): take[v.index] = (w, j); left[reg] = left.get(reg, 0) + 1
    else: left['left as they were'] = left.get('left as they were', 0) + 1
print('MERGE', which, 'weights taken:', left)
# ---- bones
bpy.context.view_layer.objects.active = rig; mirror = rig.data.use_mirror_x; rig.data.use_mirror_x = False
bpy.ops.object.mode_set(mode='EDIT'); eb = rig.data.edit_bones
for n in names:
    s = srig.data.bones[n]; e = eb.new(n); e.head, e.tail = s.head_local, s.tail_local; e.align_roll(s.matrix_local.to_3x3().col[2]); e.use_connect = False
    e.parent = eb[s.parent.name]; e.use_deform = s.use_deform; e.inherit_scale = s.inherit_scale; e.use_inherit_rotation = s.use_inherit_rotation
bpy.ops.object.mode_set(mode='OBJECT'); rig.data.use_mirror_x = mirror
for n in names:
    s, t = srig.pose.bones[n], rig.pose.bones[n]; t.rotation_mode = s.rotation_mode
    assert max(abs(rig.data.bones[n].matrix_local[i][j] - srig.data.bones[n].matrix_local[i][j]) for i in range(4) for j in range(4)) < 1e-4, n
    for c in s.constraints:
        k = t.constraints.new(c.type)
        for p in c.bl_rna.properties:
            if p.is_readonly or p.identifier in ('type', 'active', 'target'): continue
            try: setattr(k, p.identifier, getattr(c, p.identifier))
            except (TypeError, AttributeError): pass
        if hasattr(c, 'target'): k.target = rig; k.subtarget = c.subtarget
nd = 0
for f in (srig.animation_data.drivers if srig.animation_data else []):
    n = f.data_path.split('"')[1] if 'pose.bones["' in f.data_path else ''
    if n not in names: continue
    g = rig.driver_add(f.data_path, f.array_index) if f.data_path.endswith(('location', 'rotation_euler', 'rotation_quaternion', 'scale')) else rig.driver_add(f.data_path)
    for m in list(g.modifiers): g.modifiers.remove(m)
    d, sd = g.driver, f.driver; d.type = sd.type
    for v in list(d.variables): d.variables.remove(v)
    for v in sd.variables:
        q = d.variables.new(); q.name, q.type = v.name, v.type
        for x, y in zip(q.targets, v.targets):
            assert y.id == srig, (f.data_path, y.id); x.id = rig
            for p in ('data_path', 'bone_target', 'transform_type', 'transform_space', 'rotation_mode'):
                if hasattr(y, p) and (v.type != 'SINGLE_PROP' or p == 'data_path') and (v.type == 'SINGLE_PROP' or p != 'data_path'): setattr(x, p, getattr(y, p))
            if v.type == 'SINGLE_PROP' and y.data_path.startswith('["'):
                k = y.data_path[2:-2]
                if k not in rig: rig[k] = srig[k]; print('MERGE setting', k, rig[k])
    d.expression = sd.expression; nd += 1
# ---- weights
deform = {x.name for x in rig.data.bones if x.use_deform}
for i, (w, j) in take.items():
    for g in [body.vertex_groups[e.group] for e in body.data.vertices[i].groups]:
        if g.name in deform: g.remove([i])
    for k, x in w.items(): (body.vertex_groups.get(k) or body.vertex_groups.new(name=k)).add([i], x, 'REPLACE')
ad = srig.data, sbody.data
for o in (srig, sbody): bpy.data.objects.remove(o)
for d in ad:
    if d.users == 0: (bpy.data.armatures if isinstance(d, bpy.types.Armature) else bpy.data.meshes).remove(d)
bpy.context.view_layer.update(); D = [x.driver for x in rig.animation_data.drivers]
used = {body.vertex_groups[g.group].name for v in body.data.vertices for g in v.groups if g.weight > 1e-4}
print('MERGE %s: %d bones, %d drivers copied (%d in all; invalid %d, not simple %d); helpers with no vertices: %s' % (which, len(names), nd, len(D), sum(not x.is_valid for x in D), sum(not x.is_simple_expression for x in D), [n for n in names if rig.data.bones[n].use_deform and n not in used]))
json.dump({str(i): j for i, (w, j) in take.items()}, open(taken_f, 'w'))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('MERGED', out)
