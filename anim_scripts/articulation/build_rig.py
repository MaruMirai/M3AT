"""Adds the helper and push bones to a v2 body's rig, with constraints and drivers Maru can pose in Blender, and writes
the fitted weights. Saves a new file, never over its input.
  blender -b <in.blend> --python build_rig.py -- <out.blend> <fit.npz> [no-weights]
half_* / wrist_half / ankle_half: Copy Rotation 0.5 (as elbow_half). arm_swing / thigh_swing: a Damped Track down the
limb from its parent, so the limb's swing without its roll. fore_twist: the hand's turn (fore_twist_src, on the hand,
resting as the forearm does) with its swing taken out by a Damped Track down the forearm: its roll alone.
push_*: children of their half-turn bones, slid by three drivers each, a plain sum of products of the joint's own
quaternion (no function calls, so they work with auto-run scripts off)."""
import bpy, sys, os, numpy as np
from mathutils import Matrix, Vector
a = sys.argv[sys.argv.index('--') + 1:]; out = os.path.abspath(a[0]); f = np.load(a[1]); assert out != bpy.data.filepath
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; me = body.data; names = list(f['names']); W = f['W']
assert rig.matrix_world == Matrix.Identity(4) and W.shape[0] == len(me.vertices)
push = [str(x) for x in f['push']]; TRUNK = ('push_belly', 'push_back')
SPEC = {'push_glute': ('hip_half', 'thigh', (1.5, 1.9, 11.4)), 'push_groin': ('hip_half', 'thigh', (1.5, -1.5, 12.0)), 'push_hip': ('hip_half', 'thigh', (3.0, 0.2, 12.2)),
        'push_delt': ('arm_half', 'upper_arm', (2.9, 0.4, 19.0)), 'push_pit': ('arm_half', 'upper_arm', (2.4, 0.2, 17.6)),
        'push_belly': ('half_spine.001', 'spine.001', (0, -1.8, 13.7)), 'push_back': ('half_spine.001', 'spine.001', (0, 1.8, 13.7))}
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.objects.active = rig; rig.hide_set(False); rig.select_set(True)
mirror = rig.data.use_mirror_x; rig.data.use_mirror_x = False
bpy.ops.object.mode_set(mode='EDIT'); eb = rig.data.edit_bones; new = []
def like(name, parent, src, length=0.5, deform=True, at=None):
    e = eb.new(name); s = eb[src]; d = (s.tail - s.head).normalized(); h = at if at is not None else s.head
    e.head = h; e.tail = h + d * length; e.roll = s.roll; e.parent = eb[parent]; e.use_connect = False; e.use_deform = deform; new.append(name)
for p, c in (('spine', 'spine.001'), ('spine.001', 'spine.002'), ('spine.002', 'spine.003'), ('spine.003', 'spine.004')): like('half_' + c, p, c)
for s in 'LR':
    x = '.' + s
    like('wrist_half' + x, 'forearm' + x, 'hand' + x, 0.3); like('ankle_half' + x, 'shin' + x, 'foot' + x)
    like('arm_swing' + x, 'shoulder' + x, 'upper_arm' + x); like('thigh_swing' + x, 'spine', 'thigh' + x)
    like('fore_twist' + x, 'forearm' + x, 'forearm' + x, (eb['forearm' + x].tail - eb['forearm' + x].head).length)
    like('fore_twist_src' + x, 'hand' + x, 'forearm' + x, 0.3, False, eb['hand' + x].head.copy())
for n in push:
    c, ch, seed = SPEC[n]
    for e_ in ([''] if n in TRUNK else ['.L', '.R']):
        e = eb.new(n + e_); h = Vector(seed)
        if e_ == '.R': h.x = -h.x
        e.head = h; e.tail = h + Vector((0, 0, 0.4)); e.roll = 0; e.parent = eb[c + e_]; e.use_connect = False; e.use_deform = True; new.append(n + e_)
bpy.ops.object.mode_set(mode='OBJECT'); rig.data.use_mirror_x = mirror
pb = rig.pose.bones
def copy_rot(b, src, w):
    c = pb[b].constraints.new('COPY_ROTATION'); c.target = rig; c.subtarget = src; c.influence = w; c.owner_space = c.target_space = 'POSE'; c.mix_mode = 'REPLACE'
def track(b, at):
    c = pb[b].constraints.new('DAMPED_TRACK'); c.target = rig; c.subtarget = at; c.head_tail = 0.0; c.track_axis = 'TRACK_Y'
for n in new: pb[n].rotation_mode = 'QUATERNION'
for c in ('spine.001', 'spine.002', 'spine.003', 'spine.004'): copy_rot('half_' + c, c, 0.5)
for s in 'LR':
    x = '.' + s
    copy_rot('wrist_half' + x, 'hand' + x, 0.5); copy_rot('ankle_half' + x, 'foot' + x, 0.5)
    track('arm_swing' + x, 'forearm' + x); track('thigh_swing' + x, 'shin' + x)
    copy_rot('fore_twist' + x, 'fore_twist_src' + x, 1.0); track('fore_twist' + x, 'hand' + x)
    
B = lambda n: np.array(rig.data.bones[n].matrix_local)[:3, :3]
Mx = np.diag([-1.0, 1, 1]); longest = 0
rig['fitted_push'] = 1.0; rig.id_properties_ui('fitted_push').update(min=0.0, max=2.0, description='How much of the fitted push bones\' slides is used')
for n in push:
    c, ch, seed = SPEC[n]; th = f['th_' + n]
    for e_ in ([''] if n in TRUNK else ['.L', '.R']):
        child = ch + e_; A = th.T   # world slide [3] = A [3, 9] x the left child's features
        if e_ == '.R':
            T = B(ch + '.L').T @ Mx @ B(child); A = Mx @ A @ np.kron(T, T)
        A = B(n + e_).T @ A                                                   # along the push bone's own axes
        for k in range(3):
            g = A[k].reshape(3, 3)   # times (R - I), R from the quaternion (w x y z)
            co = {'xx': -2 * (g[1, 1] + g[2, 2]), 'yy': -2 * (g[0, 0] + g[2, 2]), 'zz': -2 * (g[0, 0] + g[1, 1]), 'xy': 2 * (g[0, 1] + g[1, 0]),
                  'xz': 2 * (g[0, 2] + g[2, 0]), 'yz': 2 * (g[1, 2] + g[2, 1]), 'xw': 2 * (g[2, 1] - g[1, 2]), 'yw': 2 * (g[0, 2] - g[2, 0]), 'zw': 2 * (g[1, 0] - g[0, 1])}
            d = pb[n + e_].driver_add('location', k).driver; d.type = 'SCRIPTED'
            for v in 'wxyz':
                q = d.variables.new(); q.name = v; q.type = 'TRANSFORMS'; t = q.targets[0]; t.id = rig; t.bone_target = child
                t.transform_type = 'ROT_' + v.upper(); t.rotation_mode = 'QUATERNION'; t.transform_space = 'LOCAL_SPACE'
            q = d.variables.new(); q.name = 'g'; q.type = 'SINGLE_PROP'; q.targets[0].id = rig; q.targets[0].data_path = '["fitted_push"]'
            F = lambda m: '%.4f' % co[m]
            d.expression = 'g*(x*(%s*x+%s*y+%s*z+%s*w)+y*(%s*y+%s*z+%s*w)+z*(%s*z+%s*w))' % tuple(F(m) for m in ('xx', 'xy', 'xz', 'xw', 'yy', 'yz', 'yw', 'zz', 'zw'))
            longest = max(longest, len(d.expression))
if 'no-weights' not in a:
    deform = {b.name for b in rig.data.bones if b.use_deform}; keep = set(np.load(os.path.join(os.path.dirname(a[1]), '../night_weights_data/W_half.npz'))['keep'].tolist())
    idx = [i for i in range(len(me.vertices)) if i not in keep]
    for n in names:
        if n not in body.vertex_groups: body.vertex_groups.new(name=n)
    for g in body.vertex_groups:
        if g.name in deform: g.remove(idx)
    for j, n in enumerate(names):
        g = body.vertex_groups[n]
        for i in idx:
            if W[i, j] > 0: g.add([i], float(W[i, j]), 'REPLACE')
if hasattr(rig.data, 'collections'):
    col = rig.data.collections.get('Night helpers') or rig.data.collections.new('Night helpers')
    for n in new: col.assign(rig.data.bones[n])
bpy.context.view_layer.update()
bad = [d.data_path for d in rig.animation_data.drivers if not d.driver.is_valid]
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
print('BUILT', out, len(new), 'bones; drivers', len(rig.animation_data.drivers), 'invalid', bad, 'simple', all(d.driver.is_simple_expression for d in rig.animation_data.drivers), 'longest expression', longest)
