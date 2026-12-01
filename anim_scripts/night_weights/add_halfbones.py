"""Adds half-turn helper bones at the hips and shoulders, the way the knees and elbows have them (knee_half: Copy
Rotation 0.5 from the shin, child of the thigh): hip_half.X, child of spine at thigh.X's head, Copy Rotation 0.5 from
thigh.X (pose space); arm_half.X, child of shoulder.X at upper_arm.X's head, Copy Rotation 0.5 from upper_arm.X. The
crease vertices around the joint go partly on them (build.py with halves), so the blend between the two sides turns by
half the bend instead of cutting the chord. No weights are written here.
  blender -b <in.blend> --python add_halfbones.py -- <out.blend>"""
import bpy, sys
out = sys.argv[sys.argv.index('--') + 1]
rig = bpy.data.objects['metarig']
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
eb = rig.data.edit_bones
pairs = []
for s in 'LR':
    for name, parent, src in (('hip_half.' + s, 'spine', 'thigh.' + s), ('arm_half.' + s, 'shoulder.' + s, 'upper_arm.' + s)):
        if name in eb: continue
        e = eb.new(name); t = eb[src]
        e.head = t.head; e.tail = t.head + (t.tail - t.head).normalized() * 0.6; e.roll = t.roll
        e.parent = eb[parent]; e.use_deform = True; pairs.append((name, src))
bpy.ops.object.mode_set(mode='POSE')
for name, src in pairs:
    pb = rig.pose.bones[name]; pb.rotation_mode = 'QUATERNION'
    c = pb.constraints.new('COPY_ROTATION'); c.target = rig; c.subtarget = src; c.influence = 0.5
    c.owner_space = 'POSE'; c.target_space = 'POSE'; c.mix_mode = 'REPLACE'
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=out)
print('HALF BONES ADDED', [p[0] for p in pairs])
