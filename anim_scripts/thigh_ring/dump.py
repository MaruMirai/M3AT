import bpy, sys, numpy as np
out = sys.argv[sys.argv.index('--')+1]
if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
d = {}
info = []
for ob in bpy.data.objects:
    info.append(f"OBJ {ob.name} {ob.type} parent={ob.parent.name if ob.parent else None} mods={[m.type+':'+m.name for m in getattr(ob,'modifiers',[])]}")
b = bpy.data.objects['Body']; me = b.data
n = len(me.vertices)
co = np.zeros(n*3); me.vertices.foreach_get('co', co); d['co']=co.reshape(-1,3)
d['faces'] = np.array([list(p.vertices) for p in me.polygons], dtype=object)
info.append(f"verts {n} faces {len(me.polygons)} edges {len(me.edges)} mode-saved")
if me.shape_keys:
    for kb in me.shape_keys.key_blocks:
        a = np.zeros(n*3); kb.data.foreach_get('co', a); d['key_'+kb.name]=a.reshape(-1,3)
        info.append(f"KEY {kb.name} rel={kb.relative_key.name} val={kb.value} min={kb.slider_min} max={kb.slider_max} vg={kb.vertex_group} mute={kb.mute}")
uv = me.uv_layers.active
if uv:
    a = np.zeros(len(me.loops)*2); uv.data.foreach_get('uv', a); d['uv']=a.reshape(-1,2)
    info.append(f"UV layers {[l.name for l in me.uv_layers]}")
seams = np.array([e.use_seam for e in me.edges]); d['seams']=seams
d['edges']=np.array([e.vertices[:] for e in me.edges])
info.append(f"seams {seams.sum()}")
W = np.zeros((n, len(b.vertex_groups)))
for v in me.vertices:
    for g in v.groups: W[v.index, g.group]=g.weight
d['W']=W; d['vg']=np.array([g.name for g in b.vertex_groups])
info.append(f"vgroups {len(b.vertex_groups)}")
for ob in bpy.data.objects:
    if ob.type=='ARMATURE':
        ad = ob.animation_data
        nd = len(ad.drivers) if ad else 0
        info.append(f"ARM {ob.name} bones {len(ob.data.bones)} drivers {nd} constraints {sum(len(p.constraints) for p in ob.pose.bones)} props {list(ob.keys())}")
        d['bones_'+ob.name]=np.array([ (bn.name,)+tuple(bn.head_local)+tuple(bn.tail_local) for bn in ob.data.bones], dtype=object)
        if ad:
            d['drv_'+ob.name]=np.array([f"{dr.data_path}[{dr.array_index}] {dr.driver.expression}" for dr in ad.drivers])
info.append("mats "+str([m.name for m in me.materials]))
np.savez(out, **d, info=np.array(info))
print("\n".join(info))
