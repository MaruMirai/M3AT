"""Copied from anim_scripts/realistic/build_blend.py with the names changed; the crease sizes are the stylized
elbow's and knee's girths (0.97, 0.78).
"""
"""Writes the stylized body's .blend from v2body.blend: its keys on Body and Head (corrections driven by Humanoid
times their key), and beside them a copy, Body_stylized and Head_stylized on metarig_stylized, whose joints are the
stylized body's, to pose. The copy's rig takes the game's kept-height rule: Head_stylized's ShrinkHead also
scales it to the chibi's height.   blender -b <copy of v2body.blend> --python build_blend.py -- <out.blend>"""
import bpy, sys, os, json, numpy as np
out = os.path.abspath(sys.argv[sys.argv.index('--') + 1])
D = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'Models/unused', os.environ.get('STYLIZED_DATA', 'stylized_2026-12-08_data'))
K = np.load(os.path.join(D, 'stylized_keys.npz')); r = np.load(os.path.join(D, 'stylized.npz')); X = np.load(os.path.join(D, 'stylized_extra_joints.npz'))
SC = float(r['scale'])
ob = bpy.data.objects; body, head, rig = ob['Body'], ob['Head'], ob['metarig']
bpy.context.view_layer.objects.active = rig
if bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
def driver(me, key, terms):
    """key's value is the product of terms, each (its mesh's shape keys, key name)."""
    f = me.shape_keys.key_blocks[key].driver_add('value'); f.driver.type = 'SCRIPTED'; f.driver.expression = '*'.join('abcd'[:len(terms)])
    for n, (data, k) in zip('abcd', terms):
        v = f.driver.variables.new(); v.name = n; v.type = 'SINGLE_PROP'; t = v.targets[0]
        t.id_type = 'KEY'; t.id = data.shape_keys; t.data_path = 'key_blocks["%s"].value' % k
def add(o, part):
    basis = np.array([tuple(p.co) for p in o.data.shape_keys.key_blocks[0].data])
    for n in K.files:
        p, k = n.split('__', 1)
        if k.startswith('Stylized'): k = 'Humanoid' + k[len('Stylized'):]   # (data written before the 2026-12-11 rename)
        if p != part: continue
        kb = o.shape_key_add(name=k, from_mix=False); kb.relative_key = o.data.shape_keys.key_blocks[0]
        kb.slider_min, kb.slider_max, kb.value = 0, 1, 0   # (world moves are the mesh's own: the objects are only shifted)
        kb.data.foreach_set('co', (basis + K[n]).astype(np.float32).ravel())
add(body, 'body'); add(head, 'head')
def drive(bo, he):
    for k in [x.name for x in bo.data.shape_keys.key_blocks if x.name.startswith('Humanoid_')]:
        driver(bo.data, k, [(bo.data, 'Humanoid'), (bo.data, k[len('Humanoid_'):])])
    driver(he.data, 'Humanoid', [(bo.data, 'Humanoid')])
# The copy to pose
coll = bpy.data.collections.new('Humanoid (pose this one)'); bpy.context.scene.collection.children.link(coll)
rig2 = rig.copy(); rig2.data = rig.data.copy(); rig2.name = 'metarig_stylized'; rig2.data.name = 'metarig_stylized'; coll.objects.link(rig2)
pair = []
for o, n in ((body, 'Body_stylized'), (head, 'Head_stylized')):
    c = o.copy(); c.data = o.data.copy(); c.name = n; c.data.name = n; coll.objects.link(c)
    inv = o.matrix_parent_inverse.copy(); c.parent = rig2; c.matrix_parent_inverse = inv
    for m in c.modifiers:
        if m.type == 'ARMATURE': m.object = rig2
    pair.append(c)
drive(body, head); drive(*pair)
pair[0].data.shape_keys.key_blocks['Humanoid'].value = 1
bpy.ops.object.select_all(action='DESELECT'); rig2.select_set(True); bpy.context.view_layer.objects.active = rig2
names = [str(n) for n in r['bones']]
# (X-axis mirror editing off while placing them, or setting a .R bone also moves its .L one, and the shoulder's helpers
# aren't exact mirror images of each other)
mirror = rig2.data.use_mirror_x; rig2.data.use_mirror_x = False
bpy.ops.object.mode_set(mode='EDIT'); eb = rig2.data.edit_bones; rolls = {e.name: e.z_axis.copy() for e in eb}
for e in eb: e.use_connect = False
for i, n in enumerate(names):
    e = eb[n]; e.head, e.tail = r['heads'][i], r['tails'][i]; e.align_roll(rolls[n])
bpy.ops.object.mode_set(mode='OBJECT'); rig2.data.use_mirror_x = mirror
worst = max((rig.data.bones[n].matrix_local.to_3x3().to_quaternion().rotation_difference(rig2.data.bones[n].matrix_local.to_3x3().to_quaternion()).angle, n) for n in names)
print('BUILT most a bone turned at rest: %.4f degrees (%s)' % (np.degrees(worst[0]), worst[1]))
for pb in rig2.pose.bones:
    for c in pb.constraints:
        if getattr(c, 'target', None) == rig: c.target = rig2
# The kept-height rule (SkinnedFigure.KeptHeights): the height at each ShrinkHead, a straight line, against the chibi's.
hk = pair[1].data.shape_keys.key_blocks; hk['ShrinkHead'].slider_max = 1.5   # (opens at DEFAULT_SHRINK, below)
h0 = r['HV']; h1 = h0 + np.load(os.path.join(D, 'head.npz'))['key_ShrinkHead']; base = np.load(os.path.join(D, 'base.npz'))
floor = r['P'][:, 2].min(); t0, t1 = h0[:, 2].max() - floor, h1[:, 2].max() - floor
FULL = np.load(os.path.join(D, 'head.npz'))['V'][:, 2].max() - base['V'][:, 2].min(); TALL = '(%.5f-%.5f*k)' % (t0, t0 - t1)
def shrink_var(f):
    v = f.driver.variables.new(); v.name = 'k'; v.type = 'SINGLE_PROP'; t = v.targets[0]
    t.id_type = 'KEY'; t.id = pair[1].data.shape_keys; t.data_path = 'key_blocks["ShrinkHead"].value'
L = lambda a, b: 4 * (rig2.data.bones[b].head_local - rig2.data.bones[a].head_local).length ** 2
def ring_scale():
    """How much thicker the stylized arm is at the shoulder ring: the ring's vertices' distance from the upper arm's line."""
    bn = [str(n) for n in base['bones']]; W = base['W']
    w = sum(W[:, bn.index(n)] for n in bn if n.startswith('arm_ring_') and n.endswith('.L'))
    def rad(V, a, b):
        u = (b - a) / np.linalg.norm(b - a); d = V - a; d = d - np.outer(d @ u, u); return w @ np.linalg.norm(d, axis=1) / w.sum()
    i, j = bn.index('upper_arm.L'), bn.index('forearm.L')
    return rad(r['P'], r['heads'][i], r['heads'][j]) / rad(base['V'], base['M'][i][:3, 3], base['M'][j][:3, 3])
RING = ring_scale() if any(str(n).startswith('arm_ring_') for n in base['bones']) else 1.0
print('BUILT ring push scale %.4f, upper arm %.4f' % (RING, L('upper_arm.L', 'forearm.L') ** 0.5 / 2))
for f in rig2.animation_data.drivers:
    for v in f.driver.variables:
        for t in v.targets:
            if t.id == rig: t.id = rig2
    if not f.data_path.startswith('pose.bones'): continue
    bone = f.data_path.split('"')[1]; s = bone[-1]
    e = f.driver.expression
    # (a distance measured in the world, d, is taken back to the rig's own size: times tall(ShrinkHead) / full)
    if bone.startswith('elbow_crease'):
        e = e.replace('0.8339', '%.4f' % (0.8339 * 0.97 * SC)).replace('26.2628', '%.2f' % (L('forearm.' + s, 'hand.' + s) * FULL ** 2))
        f.driver.expression = e.replace('d*d/', 'd*d*%s*%s/' % (TALL, TALL)); shrink_var(f)
    elif bone.startswith('knee_crease'):
        e = e.replace('1.4915', '%.4f' % (1.4915 * 0.78 * SC)).replace('141.2387', '%.2f' % (L('shin.' + s, 'foot.' + s) * FULL ** 2))
        f.driver.expression = e.replace('d*d/', 'd*d*%s*%s/' % (TALL, TALL)); shrink_var(f)
    elif bone.startswith(('lift_vals', 'gap_vals')) and '18.95931' in e:
        # The shoulder lift's angles, from the chord between the arm's tip and points the upper arm's length from its head
        # (2 L squared): the stylized arm's length, and the world distance taken back to the rig's size.
        f.driver.expression = e.replace('/18.95931', '*%s*%s/%.5f' % (TALL, TALL, L('upper_arm.' + s, 'forearm.' + s) / 2 * FULL ** 2)); shrink_var(f)
    elif bone.startswith('arm_ring_vals') and '3.078904' in e:
        # (the probe's own place, in the rig's units: the new upper arm's length, not scaled by the rig)
        f.driver.expression = e.replace('3.078904', '%.6f' % (L('upper_arm.' + s, 'forearm.' + s) ** 0.5 / 2))
    elif bone.startswith(('arm_ring_front', 'arm_ring_up', 'arm_ring_back', 'arm_ring_under')):
        f.driver.expression = '%.4f*(%s)' % (RING, e)   # the ring's pushes, a distance: as the arm's girth there
    elif bone.startswith(('push_belly', 'push_back')):
        f.driver.expression = '%.4f*(%s)' % (SC, e)     # the trunk's fold pushes, a distance: as the body's scale
for i in range(3):
    f = rig2.driver_add('scale', i); f.driver.type = 'SCRIPTED'; f.driver.expression = '%.5f/%s' % (FULL, TALL); shrink_var(f)
rig2['heads_tall'] = 0.0
f = rig2.driver_add('["heads_tall"]'); f.driver.type = 'SCRIPTED'; f.driver.expression = '%s/(%.5f-%.5f*k)' % (TALL, np.ptp(h0[:, 2]), np.ptp(h0[:, 2]) - np.ptp(h1[:, 2])); shrink_var(f)
# (The stylized body at two thirds: 5.3 heads is ShrinkHead about 1.05; the game would grow it about x1.08 to the chibi's height.)
# The file opens at a real adult's proportions: DEFAULT_HEADS heads tall, by ShrinkHead past its whole key (heads is
# TALL / head's height, both straight lines in k, so solved for k). Maru, 2026-12-04: 6 heads read too chibi; the game's
# own head scale slider is to be centred here.
DEFAULT_SHRINK = 1.2    # Maru, 2026-12-08 night (was 1.05)
ha, hb = np.ptp(h0[:, 2]), np.ptp(h0[:, 2]) - np.ptp(h1[:, 2])
hk['ShrinkHead'].value = DEFAULT_SHRINK; DEFAULT_HEADS = (t0 - (t0 - t1) * DEFAULT_SHRINK) / (ha - hb * DEFAULT_SHRINK); rig2['heads_tall'] = DEFAULT_HEADS
print('BUILT opens at %.2f heads: ShrinkHead %.4f' % (DEFAULT_HEADS, hk['ShrinkHead'].value))
rig2.location.x = 24.0
moves = {n: [round(float(x), 5) for x in r['heads'][i] - np.array(rig.matrix_world @ rig.data.bones[n].head_local)] for i, n in enumerate(names)}
extra = {k.replace('__', '.'): [round(float(x), 5) for x in X[k]] for k in X.files}
body['humanoid_joint_moves'] = json.dumps(moves)
t = bpy.data.texts.new('Humanoid joints (json)')
t.write(json.dumps({'about': 'How far each joint (bone head) moves at Humanoid = 1, Blender units; places_for_half_bones: whole places.',
                    'moves': moves, 'places_for_half_bones': extra}, indent=1))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=False); print('BUILT', out)
