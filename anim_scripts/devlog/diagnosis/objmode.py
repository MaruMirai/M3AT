import bpy, sys, json
for o in bpy.context.view_layer.objects:
    if o.mode != 'OBJECT': bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='OBJECT')
r = bpy.data.objects['metarig']
if r.animation_data: r.animation_data.action = None
json.dump({b.name: dict(head=list(r.matrix_world @ b.head_local), tail=list(r.matrix_world @ b.tail_local), parent=b.parent.name if b.parent else None, deform=b.use_deform,
   mat=[list(x) for x in (r.matrix_world @ b.matrix_local)]) for b in r.data.bones}, open(sys.argv[-1], 'w'))
print('props', {k: r[k] for k in r.keys() if isinstance(r[k], (int, float))})
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-2], copy=True)
