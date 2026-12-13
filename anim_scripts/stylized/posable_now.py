"""Writes a posable Humanoid copy (metarig_stylized with Body_stylized and Head_stylized, as build_blend.py makes) on the
current Models/v2body.blend, which already carries the Humanoid keys but no copy to pose (2026-12-12, for the Rimbody
renders on the Humanoid body). build_blend.py can't be re-run: its data folder is the body before the chest rebuild.
So the copy's joints are the current 'Humanoid joints (json)' moves, its tails, rolls and rewritten driver expressions
(crease sizes, the shoulder lift's arm length, the kept-height scale) taken from an older posable file's copy, dumped
by dump_posable() into a json first.

  blender -b <older posable .blend> --python posable_now.py -- dump <rig.json>
  blender -b Models/v2body.blend --python posable_now.py -- build <rig.json> <out.blend>"""
import bpy, sys, json
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
ob = bpy.data.objects

def edit(rig):
    bpy.ops.object.select_all(action='DESELECT'); rig.select_set(True); bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')

if a[0] == 'dump':
    r2, r = ob['metarig_stylized'], ob['metarig']
    edit(r2); bones = {e.name: [list(e.head), list(e.tail), list(e.z_axis)] for e in r2.data.edit_bones}; bpy.ops.object.mode_set(mode='OBJECT')
    drv = {'%s|%d' % (f.data_path, f.array_index): [f.driver.expression, [v.name for v in f.driver.variables]] for f in r2.animation_data.drivers}
    hk = ob['Head_stylized'].data.shape_keys.key_blocks
    json.dump({'bones': bones, 'drivers': drv, 'shrink': hk['ShrinkHead'].value, 'shrink_max': hk['ShrinkHead'].slider_max,
               'heads_tall': r2.get('heads_tall'), 'chibi_heads': {b.name: list(b.head_local) for b in r.data.bones}}, open(a[1], 'w'))
    print('DUMPED', len(bones), len(drv)); sys.exit(0)

d = json.load(open(a[1])); out = a[2]
body, head, rig = ob['Body'], ob['Head'], ob['metarig']
if rig.mode != 'OBJECT':
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='OBJECT')
moves = json.loads(bpy.data.texts['Humanoid joints (json)'].as_string())['moves']
coll = bpy.data.collections.new('Humanoid (pose this one)'); bpy.context.scene.collection.children.link(coll)
rig2 = rig.copy(); rig2.data = rig.data.copy(); rig2.name = 'metarig_stylized'; rig2.data.name = 'metarig_stylized'; coll.objects.link(rig2)
pair = []
for o, n in ((body, 'Body_stylized'), (head, 'Head_stylized')):
    c = o.copy(); c.data = o.data.copy(); c.name = n; c.data.name = n; coll.objects.link(c)
    inv = o.matrix_parent_inverse.copy(); c.parent = rig2; c.matrix_parent_inverse = inv
    for m in c.modifiers:
        if m.type == 'ARMATURE': m.object = rig2
    pair.append(c)
# the copies' own keys driven by their own Humanoid (the originals' drivers point at Body's)
for me in (pair[0].data, pair[1].data):
    if me.shape_keys.animation_data:
        for f in me.shape_keys.animation_data.drivers:
            for v in f.driver.variables:
                for t in v.targets:
                    if t.id == body.data.shape_keys: t.id = pair[0].data.shape_keys
                    elif t.id == head.data.shape_keys: t.id = pair[1].data.shape_keys
pair[0].data.shape_keys.key_blocks['Humanoid'].value = 1
pair[1].data.shape_keys.key_blocks['Humanoid'].value = 1   # (the head's Humanoid isn't driven by the body's in the current file)
mirror = rig2.data.use_mirror_x; rig2.data.use_mirror_x = False
edit(rig2); eb = rig2.data.edit_bones
for e in eb: e.use_connect = False
worst = 0.0
for e in eb:
    if e.name not in d['bones']: print('POSABLE no old place for', e.name); continue
    oh, ot, oz = (Vector(v) for v in d['bones'][e.name])
    nh = e.head + Vector(moves[e.name]) if e.name in moves else oh   # (moves: world, the rig's own frame unturned)
    worst = max(worst, (nh - oh).length)
    e.head, e.tail = nh, ot + (nh - oh); e.align_roll(oz)
bpy.ops.object.mode_set(mode='OBJECT'); rig2.data.use_mirror_x = mirror
print('POSABLE joints off the older copy by at most %.4f units' % worst)
for pb in rig2.pose.bones:
    for c in pb.constraints:
        if getattr(c, 'target', None) == rig: c.target = rig2
hk = pair[1].data.shape_keys.key_blocks; hk['ShrinkHead'].slider_max = d['shrink_max']
def shrink_var(f):
    if any(v.name == 'k' for v in f.driver.variables): return
    v = f.driver.variables.new(); v.name = 'k'; v.type = 'SINGLE_PROP'; t = v.targets[0]
    t.id_type = 'KEY'; t.id = pair[1].data.shape_keys; t.data_path = 'key_blocks["ShrinkHead"].value'
done = set(); changed = 0
for f in rig2.animation_data.drivers:
    for v in f.driver.variables:
        for t in v.targets:
            if t.id == rig: t.id = rig2
    key = '%s|%d' % (f.data_path, f.array_index); done.add(key)
    if key in d['drivers']:
        e, names = d['drivers'][key]
        if e != f.driver.expression:
            f.driver.expression = e; changed += 1
            if 'k' in names: shrink_var(f)
    else: print('POSABLE driver not in the older copy:', key)
for key, (e, names) in d['drivers'].items():
    if key in done: continue
    path, i = key.split('|'); i = int(i)
    if path == 'scale': f = rig2.driver_add('scale', i)
    elif path == '["heads_tall"]': rig2['heads_tall'] = 0.0; f = rig2.driver_add('["heads_tall"]')
    else: print('POSABLE older driver left out:', key); continue
    f.driver.type = 'SCRIPTED'; f.driver.expression = e; shrink_var(f)
print('POSABLE drivers rewritten from the older copy:', changed)
# The head's shrink the game uses for the style now ('M3AT body styles (json)'; the head was remade after the older copy,
# whose 1.2 shrank the new head twice), and the copy grown to the chibi's height by measuring both (the kept-height rule,
# SkinnedFigure.KeptHeights), in place of the older copy's scale drivers, whose constants were the old head's.
styles = json.loads(bpy.data.texts['M3AT body styles (json)'].as_string())
hk['ShrinkHead'].value = float(styles['Humanoid'].get('shrink', d['shrink']))
for i in range(3): rig2.driver_remove('scale', i)
rig2.scale = (1, 1, 1); rig2.location.x = 24.0
bpy.context.view_layer.update()
def tall(objs):
    dg = bpy.context.evaluated_depsgraph_get(); zs = []
    for o in objs:
        me = o.evaluated_get(dg).data; zs += [(o.matrix_world @ v.co).z for v in me.vertices]
    return max(zs) - min(zs)
for o in (body, head):
    if o.data.shape_keys:
        for k in o.data.shape_keys.key_blocks[1:]: k.value = 0
bpy.context.view_layer.update()
grow = tall((body, head)) / tall(pair); rig2.scale = (grow, grow, grow)
bpy.context.view_layer.update()
print('POSABLE grown x%.4f to the chibi height (%.3f against %.3f)' % (grow, tall(pair), tall((body, head))))
print('POSABLE scale %.4f, ShrinkHead %.3f' % (rig2.matrix_world.to_scale().x, hk['ShrinkHead'].value))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('POSABLE written', out)
