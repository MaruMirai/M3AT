# A file for Maru to move and size the stylized body's head by hand, and the step that carries what was done back
# into the rig (dev_notes/body_v2.md, "Head tweak file").
#
#   make:  blender -b Models/v2body.blend --python anim_scripts/stylized/head_tweak.py -- make <tweak.blend>
#   apply: blender -b Models/v2body.blend --python anim_scripts/stylized/head_tweak.py -- apply <tweak.blend> <out.blend>
#
# The tweak file is the rig with the stylized body shown (Stylized at 1 on Body and Head, the armature at rest) and
# the head at the style's own size (Head's ShrinkHead set to the style's "shrink", its slider opened to 1.6). Maru moves
# the head in Head's Stylized key (Edit Mode with that key active; Basis left alone), may reshape the neck in Body's
# Stylized key, and sets the size with ShrinkHead. A wire ghost (Head_before, Body_before) shows how it was; the empty
# head_joint_before marks where the head turns now.
# apply reads it against the rig: Head's and Body's Stylized keys are copied as they are; the head's move is the mean
# of its vertices' moves (reported, with how far from a plain move the edit is), added to spine.006's joint move (the
# head turns about its new place) in all three copies (the "M3AT body styles (json)" text's moves, the "Stylized joints
# (json)" text's moves, Body's stylized_joint_moves); ShrinkHead's value becomes the style's "shrink". Nothing else in
# the rig changes. The game reads all of it at the next export.
import bpy, sys, json
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:]
MODE = argv[0]
STYLE_TEXT = 'M3AT body styles (json)'
JOINTS_TEXT = 'Stylized joints (json)'
STYLE = 'Stylized'
HEAD_JOINT = 'spine.006'

def key_coords(ob, name):
    kb = ob.data.shape_keys.key_blocks[name]
    return np.array([d.co[:] for d in kb.data])

def style():
    return json.loads(bpy.data.texts[STYLE_TEXT].as_string())

if MODE == 'make':
    OUT = argv[1]
    body, head = bpy.data.objects['Body'], bpy.data.objects['Head']
    rig = [m.object for m in body.modifiers if m.type == 'ARMATURE'][0]
    shrink = style()[STYLE]['shrink']
    rig.data.pose_position = 'REST'
    for ob in (body, head):
        for k in ob.data.shape_keys.key_blocks[1:]:
            k.value = 0.0
        ob.data.shape_keys.key_blocks[STYLE].value = 1.0
    sh = head.data.shape_keys.key_blocks['ShrinkHead']
    sh.slider_max = 1.6
    sh.value = shrink
    # Ghosts of how it is now: the evaluated meshes, frozen, drawn as wire, not selectable.
    dg = bpy.context.evaluated_depsgraph_get()
    col = bpy.data.collections.new('Before (ghost)'); bpy.context.scene.collection.children.link(col)
    for ob, name in ((head, 'Head_before'), (body, 'Body_before')):
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        g = bpy.data.objects.new(name, me); col.objects.link(g)
        g.matrix_world = ob.matrix_world
        g.display_type = 'WIRE'; g.hide_select = True; g.hide_render = True
        g.show_in_front = False
    bpy.data.objects['Body_before'].hide_set(True)
    # Where the head turns now: spine.006's rest head plus the style's move.
    move = Vector(style()[STYLE]['moves'][HEAD_JOINT])
    e = bpy.data.objects.new('head_joint_before', None); col.objects.link(e)
    e.empty_display_type = 'SPHERE'; e.empty_display_size = 0.25
    e.location = rig.matrix_world @ rig.data.bones[HEAD_JOINT].head_local + move
    e.hide_select = True
    head.active_shape_key_index = list(head.data.shape_keys.key_blocks.keys()).index(STYLE)
    body.active_shape_key_index = list(body.data.shape_keys.key_blocks.keys()).index(STYLE)
    t = bpy.data.texts.new('HEAD TWEAK - read me')
    t.write('''Stylized head tweak (2026-12-10). Change what you like below, save, and hand the file back.

MOVE THE HEAD: select Head, check its active shape key is "Stylized" (Object Data > Shape Keys), Tab into Edit
Mode, select all (A) and move (G). Only move it (and small reshapes); its size is the slider below. Leave Basis alone.

SIZE: Head > Shape Keys > ShrinkHead. Now %.2f (the game's value for this style). Lower = bigger head.
About 1.0 = 5.2 heads tall, 1.2 = 5.7. Past about 1.3 the neck top may show through the jaw.

NECK (optional): select Body, active key "Stylized", Edit Mode, reshape the neck top to meet the head.

GHOST: "Before (ghost)" collection: Head_before (wire) is the head as it is now, Body_before (hidden) the body;
head_joint_before marks where the head turns now. I move the turning point with the head when I apply it.

Don't change other keys or weights here: only the Head and Body "Stylized" keys and ShrinkHead are read back.
''' % shrink)
    bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
    print('HEADTWEAK made', OUT, 'shrink', shrink)

elif MODE == 'apply':
    SRC, OUT = argv[1], argv[2]
    body, head = bpy.data.objects['Body'], bpy.data.objects['Head']
    hb, bb = key_coords(head, STYLE), key_coords(body, STYLE)
    hbase = key_coords(head, 'Basis')
    with bpy.data.libraries.load(SRC) as (src, dst):
        dst.meshes = [head.data.name, body.data.name]
    th, tb = dst.meshes[0], dst.meshes[1]
    assert len(th.vertices) == len(hbase) and len(tb.vertices) == len(bb), 'the tweak file has other vertex counts'
    tk = th.shape_keys.key_blocks
    hs = np.array([d.co[:] for d in tk[STYLE].data])
    bs = np.array([d.co[:] for d in tb.shape_keys.key_blocks[STYLE].data])
    hbase_t = np.array([d.co[:] for d in tk['Basis'].data])
    print('HEADTWEAK Head Basis untouched: %s (max %.4f)' % (np.allclose(hbase, hbase_t, atol=1e-4), np.abs(hbase - hbase_t).max()))
    d = hs - hb
    mv = d.mean(0); rest = np.linalg.norm(d - mv, axis=1)
    print('HEADTWEAK head move (x, y, z) %.3f %.3f %.3f; beyond a plain move: mean %.3f, most %.3f' % (*mv, rest.mean(), rest.max()))
    db = np.linalg.norm(bs - bb, axis=1)
    print('HEADTWEAK Body Stylized: %d vertices changed (most %.3f)' % ((db > 1e-4).sum(), db.max()))
    new_shrink = round(float(tk['ShrinkHead'].value), 4)
    # Head and Body keys, the joint moves, the shrink.
    for ob, arr in ((head, hs), (body, bs)):
        kd = ob.data.shape_keys.key_blocks[STYLE].data
        for i, p in enumerate(arr):
            kd[i].co = p
    s = style()
    old_shrink = s[STYLE]['shrink']
    s[STYLE]['shrink'] = new_shrink
    # The head bone's matrix maps object moves to world; Head and Body sit in the rig's space unrotated (checked).
    world_mv = (head.matrix_world.to_3x3() @ Vector(mv))
    jm = [round(a + b, 5) for a, b in zip(s[STYLE]['moves'][HEAD_JOINT], world_mv)]
    s[STYLE]['moves'][HEAD_JOINT] = jm
    bpy.data.texts[STYLE_TEXT].clear(); bpy.data.texts[STYLE_TEXT].write(json.dumps(s))
    j = json.loads(bpy.data.texts[JOINTS_TEXT].as_string()); j['moves'][HEAD_JOINT] = jm
    bpy.data.texts[JOINTS_TEXT].clear(); bpy.data.texts[JOINTS_TEXT].write(json.dumps(j, indent=1))
    p = json.loads(body['stylized_joint_moves']); p[HEAD_JOINT] = jm; body['stylized_joint_moves'] = json.dumps(p)
    print('HEADTWEAK shrink %s -> %s; %s move -> %s' % (old_shrink, new_shrink, HEAD_JOINT, jm))
    bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
    print('HEADTWEAK applied into', OUT)
