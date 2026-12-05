"""Prints the constraints, drivers, parents and places of the bones named after --."""
import bpy, sys
names = sys.argv[sys.argv.index('--') + 1:]
rig = bpy.data.objects['metarig']; ad = rig.animation_data
for n in names:
    b = rig.data.bones[n]; pb = rig.pose.bones[n]
    print('BONE', n, 'parent', b.parent.name if b.parent else None, 'deform', b.use_deform, 'head', tuple(round(x, 3) for x in b.head_local), 'tail', tuple(round(x, 3) for x in b.tail_local))
    for c in pb.constraints:
        print('   CON', c.type, c.name, getattr(c, 'subtarget', ''), 'infl', round(c.influence, 3), {k: getattr(c, k) for k in ('mix_mode', 'use_x', 'use_y', 'use_z', 'owner_space', 'target_space', 'track_axis', 'euler_order') if hasattr(c, k)})
    if ad:
        for fc in ad.drivers:
            if ('"%s"' % n) in fc.data_path:
                dr = fc.driver; print('   DRV', fc.data_path, fc.array_index, dr.expression, [(v.name, [(t.id.name if t.id else None, t.bone_target, t.transform_type, t.data_path, t.rotation_mode, t.transform_space) for t in v.targets]) for v in dr.variables])
print('PROPS', {k: rig[k] for k in rig.keys() if k.startswith(('roll', 'arm_'))})
