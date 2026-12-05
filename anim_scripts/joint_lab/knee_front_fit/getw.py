import bpy, numpy as np, sys
out=sys.argv[sys.argv.index('--')+1]
body=bpy.data.objects['Body']; me=body.data; rig=bpy.data.objects['metarig']
gn=[g.name for g in body.vertex_groups]; bones=[b.name for b in rig.data.bones if b.use_deform]
W=np.zeros((len(me.vertices),len(bones)))
for v in me.vertices:
    for g in v.groups:
        n=gn[g.group]
        if n in bones: W[v.index,bones.index(n)]=g.weight
V=np.array([v.co for v in me.vertices]); me.calc_loop_triangles(); T=np.array([t.vertices[:] for t in me.loop_triangles])
H={b.name:np.array(b.head_local) for b in rig.data.bones}; TL={b.name:np.array(b.tail_local) for b in rig.data.bones}
np.savez(out,W=W,bones=np.array(bones),V=V,T=T,hn=np.array(list(H)),hv=np.array(list(H.values())),tv=np.array(list(TL.values())))
print('OK')
